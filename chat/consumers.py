"""consumers.py — Fix My Car WebSocket consumer"""

import json
import asyncio
from concurrent.futures import ThreadPoolExecutor

from channels.generic.websocket import AsyncWebsocketConsumer
from asgiref.sync import sync_to_async

from .models import ChatSession, Message
from .ml_model import model_instance
import uuid


class ChatConsumer(AsyncWebsocketConsumer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.session  = None

    async def connect(self):
        await self.accept()

    async def disconnect(self, close_code):
        self.executor.shutdown(wait=False)

    async def receive(self, text_data):
        try:
            data = json.loads(text_data)
        except json.JSONDecodeError:
            return

        t = data.get("type")

        # ── Session init / resume ──────────────────────────────────────────
        if t == "init_session":
            sid = data.get("session_id")
            if sid:
                try:
                    self.session = await sync_to_async(ChatSession.objects.get)(
                        session_id=sid
                    )
                    msgs = await sync_to_async(
                        lambda: list(self.session.messages.values(
                            "role", "content", "vehicle_info"
                        ))
                    )()
                    await self.send(text_data=json.dumps({
                        "type":       "session_resumed",
                        "session_id": sid,
                        "title":      self.session.title,
                        "messages":   list(msgs),
                    }))
                    await self._push_sessions()
                    return
                except ChatSession.DoesNotExist:
                    # Stale session ID from localStorage — create fresh one
                    print(f"⚠️  Session {sid} not found — creating new session")
                    sid = None

            new_id       = str(uuid.uuid4())
            self.session = await sync_to_async(ChatSession.objects.create)(
                session_id=new_id, title="New Chat"
            )
            await self.send(text_data=json.dumps({
                "type":       "session_created",
                "session_id": new_id,
                "title":      "New Chat",
                # Tell frontend to update localStorage with new ID
                "replace_id": data.get("session_id"),
            }))
            await self._push_sessions()
            return

        # ── List sessions ──────────────────────────────────────────────────
        if t == "list_sessions":
            await self._push_sessions()
            return

        # ── Delete session ─────────────────────────────────────────────────
        if t == "delete_session":
            target = data.get("session_id")
            try:
                s = await sync_to_async(ChatSession.objects.get)(session_id=target)
                await sync_to_async(s.delete)()
                await self.send(text_data=json.dumps({
                    "type": "session_deleted", "session_id": target
                }))
            except ChatSession.DoesNotExist:
                pass
            return

        # ── User message ───────────────────────────────────────────────────
        if t == "user_message":
            if not self.session:
                await self.send(text_data=json.dumps({
                    "type": "error",
                    "message": "No active session. Please refresh."
                }))
                return

            user_msg     = (data.get("message") or "").strip()
            vehicle_info = data.get("vehicle_info")

            if not user_msg:
                return

            # Verify session still exists in DB before writing
            try:
                session_exists = await sync_to_async(
                    ChatSession.objects.filter(id=self.session.id).exists
                )()
                if not session_exists:
                    await self.send(text_data=json.dumps({
                        "type": "error",
                        "message": "Session expired. Please start a new chat."
                    }))
                    return
            except Exception:
                pass

            # Save user message
            try:
                await sync_to_async(Message.objects.create)(
                    session=self.session,
                    role="user",
                    content=user_msg,
                    vehicle_info=vehicle_info,
                )
            except Exception as e:
                print(f"⚠️  Could not save user message: {e}")
                await self.send(text_data=json.dumps({
                    "type": "error",
                    "message": "Database error. Please start a new chat."
                }))
                return

            # Auto-title from first message
            if self.session.title == "New Chat":
                short = user_msg[:60].strip()
                self.session.title = short
                await sync_to_async(self.session.save)()
                await self.send(text_data=json.dumps({
                    "type":       "session_title_updated",
                    "session_id": self.session.session_id,
                    "title":      short,
                }))

            # Conversation history (exclude the message just saved)
            history = await sync_to_async(
                lambda: list(
                    self.session.messages.order_by("timestamp")
                    .values("role", "content")
                )
            )()
            conversation_history = history[:-1]

            await self.send(text_data=json.dumps({"type": "assistant_start"}))

            full_response = ""
            try:
                loop = asyncio.get_event_loop()

                def _gen():
                    return model_instance.generate_response(
                        user_msg, vehicle_info, conversation_history
                    )

                chunks = await loop.run_in_executor(self.executor, _gen)

                for chunk in chunks:
                    full_response += chunk
                    await self.send(text_data=json.dumps({
                        "type": "assistant_token", "token": chunk
                    }))
                    await asyncio.sleep(0.015)

                final = full_response.strip()
                await sync_to_async(Message.objects.create)(
                    session=self.session, role="assistant", content=final
                )
                await sync_to_async(self.session.save)()
                await self.send(text_data=json.dumps({"type": "assistant_end"}))

            except Exception as e:
                import traceback; traceback.print_exc()
                await self.send(text_data=json.dumps({
                    "type": "error", "message": f"Error: {str(e)}"
                }))

    async def _push_sessions(self):
        sessions = await sync_to_async(
            lambda: list(
                ChatSession.objects.order_by("-updated_at")
                .values("session_id", "title", "created_at")[:60]
            )
        )()
        await self.send(text_data=json.dumps({
            "type": "sessions_list",
            "sessions": [
                {"session_id": s["session_id"], "title": s["title"],
                 "created_at": s["created_at"].isoformat()}
                for s in sessions
            ],
        }))