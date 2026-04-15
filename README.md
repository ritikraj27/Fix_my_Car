# 🚗 Fix My Car — AI-Powered Car Troubleshooting for Indian Vehicles

A conversational AI assistant that diagnoses car problems, estimates repair costs in ₹, and guides Indian vehicle owners through DIY checks — using a hybrid local + cloud AI pipeline.

---

## 🏗️ System Architecture

```
User Message
     │
     ▼
┌─────────────────────────────────────┐
│         Intent Detection            │
│  (Rule-based + local model vocab)   │
│                                     │
│  Intents: diagnosis / greeting /    │
│  cost / maintenance / owner_check / │
│  conversational / off_topic         │
└─────────────────┬───────────────────┘
                  │
        ┌─────────┴──────────┐
        │                    │
        ▼                    ▼
┌───────────────┐    ┌──────────────────────┐
│  LOCAL MLX    │    │  HuggingFace API      │
│  Fine-tuned   │    │  Llama 3 8B Instruct  │
│  Llama 3.1    │    │  (router endpoint)    │
│               │    │                      │
│  Generates    │    │  Receives:           │
│  raw domain   │───▶│  • User question     │
│  answer from  │    │  • Local raw answer  │
│  fine-tuning  │    │  • Vehicle info      │
│  knowledge    │    │  • Chat history      │
└───────────────┘    │                      │
                     │  Refines + enforces  │
                     │  structured format   │
                     └──────────┬───────────┘
                                │
                                ▼
                    ┌───────────────────────┐
                    │   Structured Response  │
                    │                       │
                    │  🔍 What's Wrong      │
                    │  ⚠️  Root Causes      │
                    │  🚦 Safe to Drive?    │
                    │  🔧 Owner Checks      │
                    │  🏭 Need a Mechanic?  │
                    │  🛠️  Workshop Plan    │
                    │  💰 Cost in ₹        │
                    └───────────────────────┘
```

### Why this hybrid approach?

The local fine-tuned model (`car_llama_mlx`) was trained on a car troubleshooting dataset specific to Indian vehicles. It has domain knowledge (Indian car brands, ₹ pricing, local workshop names) but produces inconsistent formatting due to training data quality issues. 

HuggingFace's Llama 3 8B Instruct acts as a "refinement layer" — it receives the local model's raw answer as context and produces a clean, well-structured response. The local model contributes the car-specific knowledge; the cloud model contributes the output quality.

---

## 📁 Project Structure

```
fixmycar/
├── chat/
│   ├── templates/
│   │   └── chat/
│   │       └── index.html          ← Frontend HTML
│   ├── migrations/
│   │   ├── 0001_initial.py
│   │   └── 0002_chatsession_title_updated_at.py
│   ├── models.py                   ← ChatSession + Message DB models
│   ├── consumers.py                ← WebSocket consumer (Django Channels)
│   ├── ml_model.py                 ← AI pipeline (local + HuggingFace)
│   ├── views.py                    ← HTTP views + REST API
│   ├── urls.py                     ← Chat app URL patterns
│   ├── routing.py                  ← WebSocket URL routing
│   └── apps.py
├── fixmycar/
│   ├── settings.py
│   ├── urls.py                     ← Root URL config
│   ├── asgi.py                     ← ASGI + Channels config
│   └── wsgi.py
├── static/
│   ├── css/
│   │   └── style.css               ← All styles
│   └── js/
│       └── chat.js                 ← Frontend JS (WebSocket + rendering)
├── car_llama_mlx/                  ← Fine-tuned model weights
│   ├── config.json
│   ├── tokenizer.json
│   ├── tokenizer_config.json
│   ├── generation_config.json
│   ├── chat_template.jinja
│   ├── model-00001-of-00002.safetensors
│   └── model-00002-of-00002.safetensors
├── manage.py
├── requirements.txt
├── .env                            ← API keys (not committed to git)
└── README.md
```

---

## 🤖 About the Fine-Tuned Model (`car_llama_mlx`)

### Base Model
- **Architecture:** Llama 3.1 8B (`LlamaForCausalLM`)
- **Hidden size:** 3072, **Layers:** 28, **Attention heads:** 24
- **Context length:** 131,072 tokens (with RoPE scaling)
- **Format:** MLX (Apple Silicon optimized safetensors)

### Fine-Tuning
The model was fine-tuned on a car troubleshooting dataset covering:
- Indian passenger vehicles (Maruti, Hyundai, Tata, Mahindra, Honda, Toyota, etc.)
- Common fault types: engine, transmission, electrical, brakes, steering, suspension
- India-specific context: fuel quality issues, monsoon damage, pothole wear, local workshop pricing in ₹
- 25 problem categories across 45 manufacturers

### Where the Fine-Tuned Knowledge Lives
The fine-tuned weights are stored in `car_llama_mlx/`. When you send a query:
1. `ml_model.py` loads the weights using `mlx_lm.load(MODEL_PATH_MLX)`
2. The tokenizer's `apply_chat_template()` formats the prompt correctly for this model family
3. `mlx_lm.generate()` runs inference on your Apple Silicon Mac using the MLX framework
4. The output captures domain knowledge the model learned during fine-tuning (Indian car brands, ₹ costs, local workshop context)

> **Note:** The local model's training data had some quality issues (generic phrases like "clean and test the area"). The HuggingFace refinement step detects and corrects these using a garbage-phrase detector. The fine-tuned model still contributes valuable domain context even when its raw output is imperfect.

---

## 📦 Requirements

### Hardware
- **Mac with Apple Silicon** (M1/M2/M3/M4) for MLX local inference
- **RAM:** 16GB minimum (model uses ~8GB)
- **Internet:** Required for HuggingFace API calls

### Software
- Python 3.10+
- All packages in `requirements.txt`

---

## 🔧 Installation

### 1. Clone and set up environment

```bash
git clone https://github.com/yourname/fixmycar.git
cd fixmycar

python -m venv venv
source venv/bin/activate

pip install -r requirements.txt
pip install requests
```

### 2. Set up `.env`

Create a `.env` file in the project root (see `.env.example` below):

```bash
cp .env.example .env
# Then edit .env and add your HuggingFace token
```

### 3. Get a HuggingFace API Token (Free)

1. Go to [huggingface.co/settings/tokens](https://huggingface.co/settings/tokens)
2. Click "New token" → name it "fixmycar" → Role: "Read"
3. Copy the token (starts with `hf_`)
4. Visit [huggingface.co/meta-llama/Meta-Llama-3-8B-Instruct](https://huggingface.co/meta-llama/Meta-Llama-3-8B-Instruct) and click **"Agree and access repository"** (one-time)

### 4. Database setup

```bash
python manage.py migrate
```

### 5. Run the server

```bash
python manage.py runserver --noreload
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000)

---

## ⚙️ Configuration (`.env` file)

```env
# Django
SECRET_KEY=your-django-secret-key-here
DEBUG=True

# HuggingFace API (required for quality responses)
HF_API_TOKEN=hf_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
HF_MODEL=meta-llama/Meta-Llama-3-8B-Instruct

# Local MLX model path (default: ./car_llama_mlx)
# MODEL_PATH=./car_llama_mlx
```

---

## 🔄 How a Request is Processed

```
1. User types: "my 2022 Mahindra Thar petrol engine is making noise"

2. Intent detection (rule-based):
   → Intent: "diagnosis" | Confidence: 0.85

3. Vehicle modal pops up (if no vehicle info filled yet)
   → User fills: Brand: Mahindra, Model: Thar, Year: 2022, Fuel: Petrol

4. Local MLX model generates raw answer (domain knowledge):
   → Raw output: "noise from driveshaft, transfer case, engine mounts..."
   → Garbage check: passed (not garbage)

5. HuggingFace Llama 3 8B receives:
   → System prompt with exact 7-section structure requirement
   → Vehicle info: "2022 Mahindra Thar, Petrol engine, Manual transmission"
   → User question
   → Local model's raw answer as domain context
   → Conversation history (last 5 exchanges)

6. HuggingFace returns structured markdown with \n newlines

7. Response streamed to frontend in 5-word chunks via WebSocket

8. Frontend's fmtContent() splits by \n, renders:
   - **heading** → <div class="sec-head">
   - • bullets   → <div class="bul">
   - 1. steps    → <div class="num-item">
   - YES/NO/DRIVE WITH CAUTION → <span class="safety-badge">

9. Session saved to SQLite DB with full conversation history
```

---

## 🌟 Features

- **Hybrid AI pipeline** — local model + cloud refinement
- **7-section structured diagnosis** for car problems
- **Vehicle info modal** — pops up only for car problems, disappears after sending
- **Conversational memory** — each chat session has its own history
- **Sidebar with chat history** — resume any previous conversation
- **Session persistence** — page reload returns you to your last chat
- **Safety badges** — colour-coded YES/NO/DRIVE WITH CAUTION
- **Vehicle badge** in message bubble showing car details
- **Responsive design** — works on mobile and desktop

---

## 🐛 Troubleshooting

### `FOREIGN KEY constraint failed`
Your browser has a stale session ID. The app now handles this automatically. If it persists:
```bash
# Clear the database and start fresh
python manage.py flush
python manage.py migrate
```

### HuggingFace API returns 401
```
HF_API_TOKEN is invalid or expired.
→ Generate a new token at https://huggingface.co/settings/tokens
```

### HuggingFace API returns 403
```
You haven't accepted the Llama 3 license.
→ Visit https://huggingface.co/meta-llama/Meta-Llama-3-8B-Instruct
→ Click "Agree and access repository"
```

### Local model not loading
```
MLX not installed or incompatible.
→ pip install mlx-lm
→ Requires Apple Silicon Mac (M1/M2/M3/M4)
```

### Response is too slow
```
HuggingFace free tier has rate limits.
→ Try during off-peak hours
→ Or upgrade to a HuggingFace Pro account
```

---

## 📄 License

MIT License — see LICENSE file for details.