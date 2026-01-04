# Multi-Agent Reasoning System 🧠

Rozumujący system multi-agentowy bazujący na lokalnych modelach **Ollama**.

## Architektura

- **Orchestrator**: Gemma 3 - planowanie i koordynacja
- **Coder**: CodeLlama 7B - generowanie kodu
- **Verifier**: Gemma 3 - weryfikacja i feedback
- **Pętla sprzężenia zwrotnego**: Iteracyjne doskonalenie rozwiązań
- **UI**: React + TypeScript + TailwindCSS

## Wymagania

1. **Ollama** - zainstalowana i uruchomiona
   ```bash
   # Windows: Pobierz z https://ollama.ai
   # Linux/Mac:
   curl https://ollama.ai/install.sh | sh
   ```

2. **Modele Ollama**
   ```bash
   ollama pull gemma:3
   ollama pull codellama:7b
   ```

3. **Python 3.10+** i **Node.js 18+**

## Instalacja

### Backend

```bash
cd backend

# Utwórz plik .env (skopiuj z .env.example)
copy .env.example .env

# Zainstaluj zależności
pip install -r requirements.txt
```

### Frontend

```bash
cd frontend

# Zainstaluj zależności
npm install
```

## Uruchomienie

### 1. Uruchom Ollama

```bash
ollama serve
```

### 2. Uruchom Backend (FastAPI)

```bash
cd backend
python main.py
```

Backend dostępny na: `http://localhost:8000`

### 3. Uruchom Frontend (React)

```bash
cd frontend
npm run dev
```

Frontend dostępny na: `http://localhost:5173`

## Użycie

1. Otwórz przeglądarkę na `http://localhost:5173`
2. Wprowadź zadanie programistyczne, np.:
   - "Napisz funkcję Python do sortowania listy po dacie"
   - "Stwórz algorytm wyszukiwania binarnego z obsługą błędów"
   - "Wygeneruj klasę do zarządzania kolejką zadań"
3. Kliknij "Rozpocznij rozumowanie"
4. Obserwuj w czasie rzeczywistym:
   - **Monitor Agentów**: Aktywność każdego agenta
   - **Pętla Feedback**: Iteracje i wyniki weryfikacji
   - **Kod**: Wygenerowany i weryfikowany kod
5. Użyj kontrolek do wstrzymania/wznowienia procesu

## Struktura Projektu

```
Ollama_code/
├── backend/
│   ├── agents/
│   │   ├── base_agent.py       # Klasa bazowa agentów
│   │   ├── orchestrator.py     # Agent orkiestrujący
│   │   ├── coder.py            # Agent kodujący
│   │   └── verifier.py         # Agent weryfikujący
│   ├── config.py               # Konfiguracja
│   ├── models.py               # Modele Pydantic
│   ├── ollama_client.py        # Wrapper Ollama API
│   ├── reasoning_engine.py     # Silnik rozumowania
│   ├── main.py                 # FastAPI app
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/         # Komponenty React
│   │   ├── hooks/              # Custom hooks
│   │   ├── services/           # API services
│   │   ├── types.ts            # TypeScript types
│   │   ├── App.tsx             # Główny komponent
│   │   └── main.tsx
│   ├── package.json
│   └── vite.config.ts
└── README.md
```

## API Endpoints

- `GET /api/health` - Health check
- `GET /api/models` - Lista dostępnych modeli
- `POST /api/task` - Utworzenie nowego zadania
- `GET /api/task/{task_id}` - Pobranie stanu zadania
- `POST /api/task/{task_id}/pause` - Wstrzymanie zadania
- `POST /api/task/{task_id}/resume` - Wznowienie zadania
- `WS /ws/task/{task_id}` - WebSocket do real-time updates

## Konfiguracja

Edytuj `.env` aby zmienić:
- Modele Ollama
- Max iteracje (domyślnie 5)
- Temperature (domyślnie 0.7)
- Porty API

## Troubleshooting

**Backend nie łączy się z Ollama:**
- Sprawdź czy `ollama serve` działa
- Zweryfikuj `OLLAMA_BASE_URL` w `.env`

**Frontend nie otrzymuje updates:**
- Sprawdź czy WebSocket działa (konsola przeglądarki)
- Sprawdź CORS settings w backend

**Modele nie są dostępne:**
```bash
ollama list  # Zobacz dostępne modele
ollama pull gemma:3  # Pobierz jeśli brakuje
```

## Technologie

**Backend:**
- FastAPI - Web framework
- Pydantic - Walidacja danych
- Ollama Python SDK - Integracja z LLM
- WebSocket - Real-time communication

**Frontend:**
- React 18 - UI framework
- TypeScript - Type safety
- Vite - Build tool
- TailwindCSS - Styling
- Monaco Editor - Podgląd kodu
- Lucide React - Ikony

## Licencja

MIT

## Autor

Created with ❤️ using Ollama and AI agents
