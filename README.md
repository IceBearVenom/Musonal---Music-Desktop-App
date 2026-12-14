# Musonal

**Musonal** is a lightweight desktop music player built with Tauri, React, and Python. It combines a modern desktop interface with a Python-powered backend for music discovery, audio streaming, and playback management.

---

## Download

Get the latest version of Musonal from the GitHub Releases page.

<kbd>Windows</kbd>

[**Download Musonal →**](https://github.com/IceBearVenom/Musonal---Music-Desktop-App/releases/latest)

1. Download the latest installer.
2. Run the installer.
3. Launch Musonal and enjoy your music.

---

## Preview

<!-- Add application screenshots here -->

![Musonal Preview](public/preview.png)

---

## Features

- **Music Discovery** — Search for songs through YouTube Music.
- **Audio Streaming** — Resolve audio stream URLs using yt-dlp.
- **Playback Queue** — Manage and organize your upcoming tracks.
- **Shuffle & Repeat** — Shuffle playback or repeat tracks and queues.
- **Playback Navigation** — Move between previous and next tracks.
- **Automatic Recommendations** — Discover related tracks and extend your queue.
- **Floating Desktop Interface** — Compact desktop interface.
- **Native Desktop Experience** — Powered by Tauri.

---

## Tech Stack

| Technology | Purpose |
|---|---|
| React 19 | Frontend UI |
| TypeScript | Type safety |
| Tailwind CSS 4 | Styling |
| Vite | Frontend tooling |
| Tauri 2 | Desktop framework |
| Rust | Native desktop integration |
| Python 3.12+ | Backend |
| FastAPI | Backend API |
| Uvicorn | ASGI server |
| yt-dlp | Audio stream resolution |
| ytmusicapi | YouTube Music integration |
| PyInstaller | Backend packaging |
| uv | Python dependency management |

---

## Getting Started

Want to contribute or build Musonal from source? Follow the instructions below.

### Prerequisites

- [Node.js](https://nodejs.org/)
- [npm](https://www.npmjs.com/)
- [Rust](https://www.rust-lang.org/)
- [Python 3.12+](https://www.python.org/)
- [uv](https://docs.astral.sh/uv/)
- [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/)

### Clone the Repository

```bash
git clone https://github.com/IceBearVenom/Musonal---Music-Desktop-App.git

cd Musonal---Music-Desktop-App
```

### Install Frontend Dependencies

```bash
npm install
```

### Install Backend Dependencies

```bash
cd Backend

uv sync
```

---

## Development

### Run the Backend

From the `Backend` directory:

```bash
uv run app/app.py
```

Backend API:

```text
http://127.0.0.1:5757
```

### Run the Desktop Application

From the project root:

```bash
npm run tauri dev
```

---

## Production Build

Musonal uses PyInstaller to package the Python backend into an executable, which is integrated into the Tauri application as a sidecar.

### Build the Backend

Open PowerShell inside the `Backend` directory:

```powershell
.\build.ps1
```

### Build the Desktop Application

Return to the project root:

```powershell
cd ..
```

Run the Tauri production build:

```bash
npm run tauri build
```

The generated installers and application bundles will be available in the Tauri build output directory.

---

## Project Structure

```text
Musonal/
│
├── Backend/
│   ├── app/                # Python backend source
│   ├── build/              # PyInstaller build files
│   ├── dist/               # Backend executable
│   ├── backend.spec        # PyInstaller configuration
│   ├── build.ps1           # Backend build script
│   ├── pyproject.toml      # Python project configuration
│   └── uv.lock             # Dependency lockfile
│
├── public/                 # Static assets
│
├── src/                    # React frontend
│
├── src-tauri/              # Tauri desktop application
│   ├── binaries/            # Sidecar binaries
│   ├── capabilities/
│   ├── icons/
│   ├── src/                 # Rust source
│   ├── Cargo.toml
│   └── tauri.conf.json
│
├── index.html
├── package.json
├── package-lock.json
├── tsconfig.json
└── vite.config.ts
```

---

## Contributing

Contributions, suggestions, and feedback are welcome!

If you would like to contribute:

1. Fork this repository.
2. Create a new branch.
3. Make your changes.
4. Commit and push your changes.
5. Open a pull request.

---

## License

This project is currently not distributed under a specified open-source license.

---

**Developed by [IceBearVenom](https://github.com/IceBearVenom)**

