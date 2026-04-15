"""
ml_model.py — Fix My Car
========================
Fine-tuned model: car_llama_mlx (Llama 3.1 8B, MLX format, Apple Silicon)
Cloud model: HuggingFace Inference API (configurable via .env)

The router endpoint (router.huggingface.co) only supports models from
providers you have enabled in your HF account. If the configured model
fails, we automatically try fallback models.

Recommended .env:
    HF_API_TOKEN=hf_xxxx
    HF_MODEL=Qwen/Qwen2.5-72B-Instruct          ← works on router
    # OR
    HF_MODEL=mistralai/Mistral-7B-Instruct-v0.3  ← works on router
    # OR
    HF_MODEL=meta-llama/Meta-Llama-3-8B-Instruct ← needs Fireworks/Together enabled
"""

import os, re, logging, requests
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

MODEL_PATH_MLX = "./car_llama_mlx"
HF_API_TOKEN   = os.getenv("HF_API_TOKEN", "")

# Router supports: Qwen, Mistral, some others depending on enabled providers
# We try these in order until one works
HF_MODEL_PRIMARY   = os.getenv("HF_MODEL", "Qwen/Qwen2.5-72B-Instruct")
HF_FALLBACK_MODELS = [
    "Qwen/Qwen2.5-72B-Instruct",
    "Qwen/Qwen2.5-7B-Instruct",
    "mistralai/Mistral-7B-Instruct-v0.3",
    "mistralai/Mixtral-8x7B-Instruct-v0.1",
    "HuggingFaceH4/zephyr-7b-beta",
    "microsoft/Phi-3-mini-4k-instruct",
]

# Two endpoint options — router supports more models if you have providers enabled
HF_ROUTER_URL    = "https://router.huggingface.co/v1/chat/completions"
HF_INFERENCE_URL = "https://api-inference.huggingface.co/v1/chat/completions"

RETRIEVAL_THRESHOLD = 0.65

_GARBAGE = [
    "clean and test the area", "reassemble components securely",
    "reassemble all components", "monitor system status",
    "park or lock your car", "park your car on a flat surface",
    "inspect the area for visible damage", "locate the no start",
    "replace or repair the no start", "clean the area with appropriate materials",
    "type: type", "type type type", "user: no user",
]

_PREAMBLE = re.compile(
    r"^(i('ve| have) (cleaned|restructured|reformatted|reorganized)[^.]*\.\s*"
    r"|here'?s? (?:is |the |my |a )?(?:answer|response|restructured)[^:]*:\s*"
    r"|let me (?:provide|give|offer)[^.]*\.\s*"
    r"|i can provide[^.]*\.\s*"
    r"|given the details[^.]*:\s*)+",
    re.IGNORECASE
)

def _is_garbage(text: str) -> bool:
    t = text.lower()
    if sum(1 for p in _GARBAGE if p in t) >= 2: return True
    if re.search(r'\b\d+\.\s+\d+\.\s+\d+\.', t): return True
    if re.search(r'\b(\w{4,})\b(?:.{0,30}\b\1\b){3,}', t, re.IGNORECASE): return True
    return False

def _strip_preamble(text: str) -> str:
    return _PREAMBLE.sub('', text).strip()


# ── HuggingFace API with automatic model fallback ───────────────────────────
def _hf_chat(messages: list[dict], max_tokens: int = 700) -> str:
    """
    Try the configured model first, then fallback models.
    Tries router endpoint first, then standard inference endpoint.
    """
    if not HF_API_TOKEN:
        raise ValueError(
            "HF_API_TOKEN not set in .env\n"
            "Get a free token at https://huggingface.co/settings/tokens"
        )

    headers = {
        "Authorization": f"Bearer {HF_API_TOKEN}",
        "Content-Type":  "application/json",
    }

    # Build list of (endpoint, model) pairs to try
    attempts = []
    # Primary model on both endpoints
    attempts.append((HF_ROUTER_URL,    HF_MODEL_PRIMARY))
    attempts.append((HF_INFERENCE_URL, HF_MODEL_PRIMARY))
    # Fallbacks on both endpoints
    for m in HF_FALLBACK_MODELS:
        if m != HF_MODEL_PRIMARY:
            attempts.append((HF_ROUTER_URL,    m))
            attempts.append((HF_INFERENCE_URL, m))

    last_error = None
    for url, model in attempts:
        try:
            resp = requests.post(
                url,
                headers=headers,
                json={
                    "model":       model,
                    "messages":    messages,
                    "max_tokens":  max_tokens,
                    "temperature": 0.65,
                    "top_p":       0.9,
                    "stream":      False,
                },
                timeout=60,
            )
            if resp.status_code == 200:
                result = resp.json()["choices"][0]["message"]["content"].strip()
                if url != HF_ROUTER_URL or model != HF_MODEL_PRIMARY:
                    print(f"  ✅ HF success with {model} on {url.split('/')[2]}")
                return result
            elif resp.status_code in (400, 422):
                # Model not supported — try next
                err = resp.json().get("error", {})
                print(f"  ⚠️  {model} not available ({err.get('code','?')}), trying next…")
                last_error = f"{model}: {err.get('message', resp.text[:100])}"
                continue
            elif resp.status_code == 503:
                # Model loading — try next
                print(f"  ⚠️  {model} loading (503), trying next…")
                last_error = f"{model}: loading"
                continue
            else:
                last_error = f"HF API {resp.status_code}: {resp.text[:200]}"
                print(f"  ⚠️  {last_error}")
                continue
        except requests.Timeout:
            print(f"  ⚠️  {model} timed out, trying next…")
            last_error = f"{model}: timeout"
            continue
        except Exception as e:
            last_error = str(e)
            continue

    raise RuntimeError(
        f"All HuggingFace models failed. Last error: {last_error}\n"
        f"Add HF_MODEL=Qwen/Qwen2.5-72B-Instruct to your .env file."
    )


# ── Model class ─────────────────────────────────────────────────────────────
class CarTroubleshootingModel:
    _instance  = None
    _mlx_model = None
    _tokenizer = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def _load_local(self):
        if self._mlx_model is not None: return
        try:
            from mlx_lm import load
            print("🚀 Loading local MLX model (Llama 3.1 8B fine-tuned)…")
            self._mlx_model, self._tokenizer = load(MODEL_PATH_MLX)
            print("✅ Local MLX model loaded")
        except Exception as e:
            logger.warning(f"⚠️  Local model failed: {e}")

    def _detect_intent(self, message: str) -> str:
        m  = message.lower().strip()
        wc = len(m.split())

        car_signal = any(k in m for k in [
            "car","engine","wheel","brake","noise","start","gear","oil","tyre",
            "tire","clutch","battery","smoke","leak","vibrat","steer","exhaust",
            "coolant","transmission","vehicle","driving","rpm","fuel","mileage",
            "service","horn","ac","headlight","wiper","dashboard","warning light",
            "overheating","cranking","idle","accelerat","suspension","shock",
            "alternator","fuse","spark plug","radiator","timing","belt","chain",
        ])

        conversational_kw = [
            "is it related","is this related","are they related","is it the same",
            "same issue","same problem","previous issue","previous problem",
            "earlier issue","what did you mean","can you explain","tell me more",
            "elaborate","clarify","what do you think","your opinion",
            "why did you say","how so","really?","are you sure","is that correct",
            "could it be","what if","what else","anything else","is that all",
            "related to","connection between","caused by the same",
        ]
        if any(k in m for k in conversational_kw):
            return "conversational"

        greeting_starts = [
            "hi","hello","hey","hii","helo","good morning","good evening",
            "good night","good afternoon","howdy","namaste","namaskar",
            "what's up","sup","how are you","how r u","thanks","thank you",
            "ok","okay","cool","great","awesome","bye","goodbye",
            "who are you","what are you","what can you do","introduce yourself",
            "tell me about yourself","help",
        ]
        if not car_signal:
            if any(m.startswith(g) or m == g for g in greeting_starts): return "greeting"
            if wc <= 5: return "greeting"

        off_topic = [
            "recipe","cook","food","weather forecast","stock market","politics",
            "movie","cricket score","football score","homework",
            "write a poem","tell me a joke","music","dance","relationship",
            "medical advice","hospital",
        ]
        if any(k in m for k in off_topic) and not car_signal: return "off_topic"

        if any(k in m for k in [
            "check it myself","fix it myself","do it myself","diy",
            "how can i check","preliminary inspection","guide me through","myself",
        ]): return "owner_check"

        if any(k in m for k in [
            "cost","price","how much","estimate","repair cost",
            "₹","rupee","rs.","charge","quote","expensive","cheap",
        ]): return "cost"

        if any(k in m for k in [
            "service schedule","maintenance schedule","how often",
            "service interval","oil change interval","periodic service",
            "service due","when to service","next service",
        ]): return "maintenance"

        if any(k in m for k in [
            "what is","explain ","difference between","pros and cons",
            "which is better","tell me about","define ","how does",
        ]): return "general_info"

        return "diagnosis"

    def _confidence(self, message: str, intent: str) -> float:
        if intent in ("greeting","off_topic","conversational"): return 0.10
        if intent == "general_info": return 0.50
        m    = message.lower()
        wc   = len(m.split())
        base = 0.45 if wc < 4 else (0.60 if wc < 8 else 0.75)
        if any(k in m for k in ["noise","sound","vibrat","leak","smoke","start","brake",
            "gear","clutch","engine","battery","tyre","tire","exhaust","coolant","oil",
            "transmission","accelerat","rpm","overheat","shudder","judder","crank"]):
            base = min(base + 0.15, 1.0)
        if any(b in m for b in ["maruti","suzuki","swift","baleno","hyundai","i20","creta",
            "tata","nexon","punch","mahindra","honda","city","toyota","innova","fortuner",
            "kia","seltos","volkswagen","skoda","renault","nissan","ford","mg","jeep",
            "bmw","audi","mercedes","alto","dzire","wagon","ertiga","brezza","verna",
            "xuv","scorpio","bolero","compass","thar","duster","safari"]):
            base = min(base + 0.10, 1.0)
        return base

    def _system_prompt(self, intent: str) -> str:
        base = (
            "You are Fix My Car — an expert AI automotive advisor for Indian vehicle owners.\n"
            "You know Indian roads, monsoon damage, fuel quality, and local workshop pricing in ₹.\n"
            "Be specific, practical, safety-focused. Never repeat yourself. Stop once done.\n"
            "CRITICAL: Do NOT start with 'I've cleaned up', 'Here's the answer', 'Let me provide' etc. "
            "Start directly with the content.\n\n"
        )

        if intent == "greeting":
            return base + "Reply warmly in 3-4 lines. Mention what you can help with. Do NOT diagnose anything."

        if intent == "off_topic":
            return base + "In 2-3 lines say you only handle automotive topics and invite a car question."

        if intent == "conversational":
            return base + (
                "Answer this follow-up question in 2-5 sentences using the conversation context.\n"
                "NO section headings. NO bullet lists. Just answer naturally."
            )

        if intent == "diagnosis":
            return base + (
                "Diagnose the car problem using EXACTLY these 7 headings in this order.\n"
                "Format: **[emoji] Heading Name** followed by the content.\n\n"
                "**🔍 What's Wrong** — 1-2 sentences.\n"
                "**⚠️ Root Causes** — use * for each bullet point\n"
                "**🚦 Is It Safe to Drive?** — start with YES / NO / DRIVE WITH CAUTION\n"
                "**🔧 Owner Checks (Do These First)** — numbered steps 1. 2. 3.\n"
                "**🏭 Do You Need a Mechanic?** — YES/NO with reason\n"
                "**🛠️ Workshop Plan** — use * for each bullet point\n"
                "**💰 Estimated Cost (India)** — Local/FNG: ₹X-Y, Authorised: ₹X-Y\n\n"
                "Be specific to the vehicle (brand, model, year, fuel type)."
            )

        if intent == "owner_check":
            return base + (
                "**🔧 Owner Checks (Step by Step)** — numbered steps 1. 2. 3.\n"
                "**🚨 Stop & Call a Mechanic If:** — use * for each bullet\n"
                "**📋 What to Tell the Mechanic** — use * for each bullet\n"
            )

        if intent == "cost":
            return base + (
                "**🔍 What's Wrong** — 1 line\n"
                "**🔩 Parts & Labour Involved** — use * for each bullet\n"
                "**💰 Estimated Cost in ₹** — Local/FNG: ₹X-Y, Authorised: ₹X-Y\n"
                "**📊 What Affects the Cost** — use * for each bullet\n"
            )

        if intent == "maintenance":
            return base + (
                "**📅 Service Intervals** — use * for each item\n"
                "**🔑 What's Done at Each Service** — use * for each bullet\n"
                "**💡 Tips for Indian Conditions** — use * for each bullet\n"
            )

        return base + "Give a clear answer. Use bullet points (* ) where helpful. Use Indian car examples."

    def _vehicle_sentence(self, vehicle_info: dict | None) -> str:
        if not vehicle_info: return ""
        filled = {k: str(v).strip() for k, v in vehicle_info.items() if str(v or "").strip()}
        if not filled: return ""
        parts = []
        if filled.get("year") and filled.get("brand"):
            parts.append(f"{filled['year']} {filled['brand'].title()} {filled.get('model','').title()}".strip())
        elif filled.get("brand"):
            parts.append(f"{filled['brand'].title()} {filled.get('model','').title()}".strip())
        if filled.get("fuel"):         parts.append(f"{filled['fuel']} engine")
        if filled.get("transmission"): parts.append(f"{filled['transmission']} transmission")
        if filled.get("location"):     parts.append(f"in {filled['location']}")
        return ("My car is a " + ", ".join(parts) + ".") if parts else ""

    def _local_raw(self, intent, user_message, vehicle_info, conversation_history):
        if self._mlx_model is None: return ""
        try:
            from mlx_lm import generate as mlx_generate
            messages = [{"role": "system", "content":
                "You are Fix My Car, an expert for Indian vehicles. "
                "Answer accurately with specific technical details. "
                "Do not add preambles."}]
            if conversation_history:
                for msg in conversation_history[-8:]:
                    r = msg.get("role","user")
                    c = (msg.get("content") or "").strip()
                    if r in ("user","assistant") and c:
                        messages.append({"role": r, "content": c})
            user_parts = []
            v = self._vehicle_sentence(vehicle_info)
            if v: user_parts.append(v)
            user_parts.append(user_message.strip())
            messages.append({"role": "user", "content": "\n".join(user_parts)})
            prompt  = self._tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
            max_tok = 80 if intent in ("greeting","off_topic","conversational") else 380
            raw = mlx_generate(self._mlx_model, self._tokenizer, prompt=prompt, max_tokens=max_tok, verbose=False)
            raw = re.sub(r"<\|[^|>]+\|>", " ", raw)
            raw = re.sub(r"\s+", " ", raw).strip()
            print(f"  📦 Local ({len(raw)}ch): {raw[:100]}…")
            return raw
        except Exception as e:
            print(f"  ⚠️  Local error: {e}")
            return ""

    def _hf_refine(self, intent, user_message, vehicle_info, conversation_history, local_raw, confidence):
        messages = [{"role": "system", "content": self._system_prompt(intent)}]

        if conversation_history:
            for msg in conversation_history[-10:]:
                r = msg.get("role","user")
                c = (msg.get("content") or "").strip()
                c = re.sub(r"^My car(?: is a)?[^\n]*\n", "", c, flags=re.MULTILINE).strip()
                if r in ("user","assistant") and c:
                    messages.append({"role": r, "content": c})

        parts = []
        v = self._vehicle_sentence(vehicle_info)
        if v: parts.append(v)
        parts.append(user_message.strip())

        if local_raw and not _is_garbage(local_raw) and len(local_raw) > 40:
            parts.append("\n[Local model context — use as reference, improve as needed]:\n" + local_raw)
        elif _is_garbage(local_raw):
            print("  🗑️  Garbage — HF answers independently")

        messages.append({"role": "user", "content": "\n".join(parts)})
        max_tok = 120 if intent in ("greeting","off_topic","conversational") else 800
        return _hf_chat(messages, max_tokens=max_tok)

    def generate_response(self, user_message, vehicle_info=None, conversation_history=None):
        self._load_local()
        user_message = user_message.strip()
        intent       = self._detect_intent(user_message)
        confidence   = self._confidence(user_message, intent)
        print(f"🔮 Intent: {intent} | Confidence: {confidence:.2f}")

        print("  🤖 Local model…")
        local_raw = self._local_raw(intent, user_message, vehicle_info or {}, conversation_history or [])

        print("  🌐 HuggingFace…")
        try:
            final = self._hf_refine(intent, user_message, vehicle_info or {}, conversation_history or [], local_raw, confidence)
            print(f"✅ HF ({len(final)}ch)")
        except Exception as e:
            print(f"  ⚠️  All HF models failed: {e}")
            final = (local_raw if local_raw and not _is_garbage(local_raw) else self._emergency(intent))

        final = self._clean(final)
        print(f"✅ Final: {len(final)}ch")

        words  = final.split()
        chunks = [" ".join(words[i:i+5]) + " " for i in range(0, len(words), 5)]
        return chunks

    def _clean(self, text: str) -> str:
        if not text: return text
        text = re.sub(r"<\|[^|>]+\|>", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        text = _strip_preamble(text)
        echo = re.compile(r"\b(User\s*:|System\s*:|Task\s*:|Local model context)", re.IGNORECASE)
        m = echo.search(text)
        if m and m.start() > 80: text = text[:m.start()].strip()
        text = re.sub(r'\b([A-Za-z]{4,})(\s*[:\-]?\s*\1){2,}', r'\1', text, re.IGNORECASE)
        sentences = re.split(r"(?<=[.!?])\s+", text)
        seen, uniq = set(), []
        for s in sentences:
            s = s.strip()
            if not s: continue
            key = re.sub(r'\s+', ' ', s.lower())[:80]
            if key in seen: continue
            seen.add(key); uniq.append(s)
            if len(uniq) >= 60: break
        return " ".join(uniq).strip()

    def _emergency(self, intent: str) -> str:
        if intent == "greeting":
            return ("Hello! 👋 I'm Fix My Car — your AI automotive advisor for Indian vehicles. "
                    "I can diagnose car problems, check if it's safe to drive, guide DIY inspections, "
                    "and estimate repair costs in ₹. What's going on with your car?")
        if intent == "off_topic":
            return "I specialise in automotive troubleshooting for Indian vehicles. Ask me a car question! 🚗"
        return "I'm having trouble connecting right now. Please try again in a moment."


model_instance = CarTroubleshootingModel()