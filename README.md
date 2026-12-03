# 🎃 The Haunted Pomodoro

A spooky desktop Pomodoro productivity timer built in **Python** and packaged as a standalone **Windows `.exe`** for **Kiroween** (**Costume Contest**).

Seal a task ritual, stay focused while the carved pumpkin glows warmly, and risk cursing your session if you give up early—with every completed or cursed run logged in a persistent **Grimoire** (`grimoire.json`).

---

## ✨ Features

* **Animated Jack-o'-Lantern UI:** Custom-drawn pumpkin rendered with `tkinter.Canvas` and styled with `CustomTkinter`, featuring a pulsing aura and visual shifts between waiting, active ritual, and cursed states.
* **Ritual Task & Countdown:** Name your task before starting a standard **25-minute** focus block.
* **10-Second Demo Mode:** Built-in fast-forward demo button so judges and reviewers can test a full ritual cycle quickly.
* **Abandon & Curse Mechanic:** Abandoning a session early breaks the ritual, switches the pumpkin into a cursed state, and records the outcome as cursed.
* **Persistent Grimoire (`grimoire.json`):** Automatically saves timestamps, task names, and session statuses across app launches.
* **Standalone Windows Executable (`.exe`):** Ready to run on Windows without requiring manual dependency setup.

---

## 🚀 How to Run (Windows `.exe`)

1. Download the `.exe` executable from the project's **Releases** (or build folder).
2. Double-click the `.exe` file to launch **The Haunted Pomodoro** on Windows.
3. Enter a task, click **▶ Démarrer (25m)** (or **⚡ Mode Démo Jury (10 sec)**), and track your progress in the **Grimoire**.

> **Note:** A `grimoire.json` file will be created automatically in the working directory to store your session history.

---

## 🛠️ Running from Source (Optional)

If you want to run or modify the Python source code directly:

```bash
pip install customtkinter
python haunted_pumpkin.py
