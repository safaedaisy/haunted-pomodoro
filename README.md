# 🧙‍♀️ The Haunted Pomodoro

> *Focus… or she will make you her next victim.*

**The Haunted Pomodoro** is a spooky desktop Pomodoro timer built in **Python** and packaged as a standalone **Windows `.exe`**, created for **Kiroween** (**Costume Contest**).

A charming witch keeps you company while you work. But the longer the session runs, the more she changes: her smile fades, her voice turns threatening, and she finally reveals her true form as a demon. Every completed or cursed session is recorded in a persistent **Grimoire** (`grimoire.json`).

---

## 📸 Preview

<p align="center">
  <img src="https://github.com/user-attachments/assets/9a730fd6-1e88-4050-a55b-afbf7eb69765" width="260" alt="Start of the session: The Charming Witch">
  &nbsp;&nbsp;&nbsp;&nbsp;
  <img src="https://github.com/user-attachments/assets/0210c858-ebae-4c9a-abb1-7e13768e087a" width="260" alt="End of the session: The Demonic Witch">
</p>

<p align="center">
  <b>Start: The Charming Witch greets you with a smile.</b>
  &nbsp;&nbsp;➜&nbsp;&nbsp;
  <b>End: Her dark and terrifying side takes over.</b>
</p>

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
```

---

## 👥 Team

* Safae Elouarit
* Khadija Dhikli
