# scifi-dark-pipeline

Pipeline em Python (Windows / Python 3.11+) para lançar e operar um canal dark em inglês no YouTube focado no subnicho **Underrated & Mind-Bending Sci-Fi Thrillers** (vídeos 16:9, 1080p, 8 a 10 minutos), combinando trechos curtos e sempre mudos de trailers públicos com gráficos autorais em estética HUD cinematográfica.

---

## 1. Estrutura do Projeto

```text
scifi-dark-pipeline/
├── main.py                  # CLI: doctor, setup-channel, init, script, render, upload-unlisted
├── requirements.txt         # Dependências Python
├── .env.example             # Modelo de variáveis de ambiente
├── assets/
│   ├── music/               # Trilhas synth/ambient sci-fi livres de direitos (YouTube Audio Library)
│   └── fonts/               # Fontes .ttf/.otf opcionais (fallback automático para C:\Windows\Fonts)
├── branding/                # channel_profile.json, avatar.png (800x800), banner.png (2560x1440)
├── projects/
│   └── <slug_do_filme>/
│       ├── brief.json
│       ├── trailer.mp4
│       ├── script.json
│       ├── audio/
│       ├── cards/
│       ├── final_video.mp4
│       ├── subtitles.srt
│       └── youtube_metadata.txt
└── src/
    ├── config.py            # CHANNEL_NICHE parametrizado, paleta sci-fi, validação de dependências
    ├── channel_setup.py     # 10 nomes sci-fi, checagem @handle no YouTube e geração de avatar/banner
    ├── ingest.py            # brief.json + download de trailer via yt-dlp
    ├── script_gen.py        # Roteiro em inglês sem IA: scripts/<slug>.json ou gerador determinístico
    ├── audio_gen.py         # Narração ElevenLabs + fallback gratuito edge-tts
    ├── visuals.py           # Cartões 1920x1080 (title, concept, quote, scorecard e stills HUD)
    ├── renderer.py          # Montagem FFmpeg (clips <= 4.5s mudos, >=45% gráficos, -24 dB, SRT)
    ├── packager.py          # 3 títulos de alto CTR, capítulos automáticos, créditos e tags
    └── uploader.py          # Upload via YouTube Data API v3 SEMPRE como unlisted
```

---

## 2. Como Alterar o Subnicho Editorial

O foco do canal é parametrizado em `src/config.py` e pode ser sobrescrito no `.env`:

```python
CHANNEL_NICHE = os.getenv("CHANNEL_NICHE", "Underrated & Mind-Bending Sci-Fi")
```

Para mudar o subnicho no futuro, basta ajustar `CHANNEL_NICHE` no `.env` ou diretamente em `src/config.py`.

---

## 3. Instalação e Validação no Windows

### 3.1. Pré-requisitos (`ffmpeg` e `yt-dlp`)

- **FFmpeg / FFprobe**: já validado em `D:\ffmpeg\bin\ffmpeg.exe` e `D:\ffmpeg\bin\ffprobe.exe` no `PATH` do Windows. Caso rode em outra máquina:
  ```powershell
  winget install Gyan.FFmpeg
  ```
- **yt-dlp**: instalado automaticamente dentro do ambiente virtual `.venv` via `requirements.txt` (o módulo `src/config.py` detecta tanto `yt-dlp.exe` no `PATH` quanto `python -m yt_dlp`).

### 3.2. Criar ambiente virtual e instalar pacotes

Abra o PowerShell na pasta `scifi-dark-pipeline`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

*(Observação: se o Google Drive impedir symlinks ao criar `.venv`, use `python -m venv .venv --copies`.)*

### 3.3. Configurar `.env` e OAuth do YouTube

1. Copie `.env.example` para `.env`:
   ```powershell
   Copy-Item .env.example .env
   ```
2. Preencha no `.env`:
   - `TMDB_API_KEY` (opcional): dados de elenco, equipe, orçamento e imagens oficiais. Nenhuma chave de IA é necessária.
   - `ELEVENLABS_API_KEY` (opcional): se ficar vazia, o pipeline usa automaticamente o fallback gratuito `edge-tts` com voz grave em inglês (`en-US-ChristopherNeural`).
3. Para usar `upload-unlisted`:
   - No Google Cloud Console, ative a **YouTube Data API v3**, crie credenciais **OAuth 2.0 Client ID (Desktop app)** e salve o arquivo JSON como `client_secrets.json` na raiz de `scifi-dark-pipeline`.
4. **Trilha sonora**:
   - Baixe 1 ou mais faixas instrumentais **dark ambient / synth sci-fi** sem copyright na **Biblioteca de Áudio do YouTube (YouTube Audio Library)** e coloque os arquivos `.mp3` ou `.wav` em `assets/music/`. O renderer mixa automaticamente a trilha em **-24 dB**.

---

## 4. Comandos de Teste e Validação

Execute no PowerShell dentro de `scifi-dark-pipeline` com o `.venv` ativo:

```powershell
# 1. Validar Python 3.11+, ffmpeg, ffprobe, yt-dlp, fontes e variáveis
.\.venv\Scripts\python.exe main.py doctor

# 2. Verificar compilação de todos os módulos Python
.\.venv\Scripts\python.exe -m py_compile main.py src\*.py

# 3. Testar pesquisa de nomes e disponibilidade de @handles sem sobrescrever branding/
.\.venv\Scripts\python.exe main.py setup-channel --check-only

# 4. Verificar versões diretas no terminal
ffmpeg -version
ffprobe -version
.\.venv\Scripts\python.exe -m yt_dlp --version
```

---

## 5. Fluxo Completo de Produção de Vídeo

1. **Pesquisar nome, checar `@handle` e gerar branding (Avatar 800x800 + Banner 2560x1440):**
   ```powershell
   .\.venv\Scripts\python.exe main.py setup-channel
   # ou automático:
   .\.venv\Scripts\python.exe main.py setup-channel --auto
   ```

2. **Inicializar projeto do filme (`brief.json` + download do trailer oficial em `trailer.mp4`):**
   ```powershell
   .\.venv\Scripts\python.exe main.py init `
     --title "Coherence" `
     --year 2013 `
     --director "James Ward Byrkit" `
     --studio "Oscilloscope Laboratories" `
     --trailer-url "https://www.youtube.com/watch?v=sEceEz1RUbA" `
     --subgenre "quantum reality thriller" `
     --why-overlooked "Released with a tiny $50k micro-budget and minimal theatrical marketing." `
     --thesis "Proves high-concept multiverse dread works better with one house and sharp dialogue than $200M CGI." `
     --notes "Shot over 5 nights with improvised natural dialogue" "Uses colored glowsticks as a clean visual state machine" "Escalates paranoia before revealing any sci-fi rules"
   ```

3. **Gerar roteiro analítico sem IA (usa `scripts/<slug>.json` se existir; senão, o gerador determinístico):**
   ```powershell
   .\.venv\Scripts\python.exe main.py script --slug coherence
   ```
   Abra `projects\coherence\script.json`, revise o texto, ajuste notas do Sci-Fi Scorecard se quiser e só então avance.

4. **Renderizar narração, cartões 1080p, vídeo final, legendas `.srt` e `youtube_metadata.txt`:**
   ```powershell
   # Usando fallback gratuito edge-tts (ou remova --tts-engine para usar ElevenLabs se configurado):
   .\.venv\Scripts\python.exe main.py render --slug coherence --tts-engine edge
   ```

5. **Enviar para o YouTube sempre como NÃO LISTADO (`privacyStatus="unlisted"`) para checar Content ID:**
   ```powershell
   .\.venv\Scripts\python.exe main.py upload-unlisted --slug coherence --title-index 0
   ```
   Abra o link exibido do YouTube Studio, aguarde a verificação de direitos autorais/Content ID finalizar sem restrições e só então publique manualmente.

---

## 6. Modo Automático em Lote (`queue.json` + `batch`)

Para produzir vários filmes em sequência sem digitar comando por comando, edite a fila em `queue.json` (modelo em `queue.example.json` com 5 filmes pré-configurados: *Coherence*, *Moon*, *Primer*, *Predestination* e *Upgrade*). Se `trailer_url` ficar vazio (`""`), o `yt-dlp` busca automaticamente o trailer oficial no YouTube (`ytsearch1:<título> <ano> official trailer`).

O modo lote é **idempotente e retomável**: etapas já prontas em disco (`brief.json` + `trailer.mp4`, `script.json`, `final_video.mp4` + `metadata.json` ou `video_id`) são puladas automaticamente, e `queue.json` é atualizado após cada etapa.

```powershell
# 1. Ver o estado da fila e arquivos prontos em disco (B=Brief, T=Trailer, S=Script, V=Video)
.\.venv\Scripts\python.exe main.py queue list

# 2. Simular o lote sem alterar arquivos nem chamar APIs (dry-run)
.\.venv\Scripts\python.exe main.py batch --dry-run --until upload-unlisted

# 3. Gerar apenas briefs + trailers + roteiros para revisão antes de renderizar
.\.venv\Scripts\python.exe main.py batch --until script

# 4. Rodar a esteira até o vídeo final para 1 filme da fila (usando fallback gratuito edge-tts)
.\.venv\Scripts\python.exe main.py batch --until render --limit 1 --tts-engine edge

# 5. Esteira 100% automática até o upload SEMPRE como Não Listado (unlisted)
.\.venv\Scripts\python.exe main.py batch --until upload-unlisted --limit 1

# 6. Resetar um filme com falha para tentar novamente
.\.venv\Scripts\python.exe main.py queue reset --slug coherence
```

Você também pode executar diretamente pelo atalho de lote no Windows:

```powershell
.\run_batch.bat --until render --limit 1 --tts-engine edge
```

