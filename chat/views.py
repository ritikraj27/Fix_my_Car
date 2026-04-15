from django.shortcuts import render
from django.http import JsonResponse
from .models import ChatSession, Message


def index(request):
    return render(request, 'chat/index.html')


def api_sessions(request):
    """REST endpoint to get all chat sessions."""
    sessions = list(
        ChatSession.objects.all().values('session_id', 'title', 'created_at')[:50]
    )
    return JsonResponse({
        "sessions": [
            {
                "session_id": s["session_id"],
                "title": s["title"],
                "created_at": s["created_at"].isoformat(),
            }
            for s in sessions
        ]
    })


def api_session_messages(request, session_id):
    """REST endpoint to get messages for a session."""
    try:
        session = ChatSession.objects.get(session_id=session_id)
        msgs = list(session.messages.values('role', 'content', 'vehicle_info', 'timestamp'))
        return JsonResponse({
            "session_id": session_id,
            "title": session.title,
            "messages": [
                {
                    "role": m["role"],
                    "content": m["content"],
                    "vehicle_info": m["vehicle_info"],
                }
                for m in msgs
            ]
        })
    except ChatSession.DoesNotExist:
        return JsonResponse({"error": "Session not found"}, status=404)