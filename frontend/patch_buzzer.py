"""
Buzzer with an ON/OFF button for SafeSite.AI (run after patch_profile.py and the site access patches).

  - A repeating two-tone buzzer sounds (about 10 s) when the site camera sees an unknown face, and (about 4 s)
    when a new HIGH or CRITICAL violation is detected. Violation buzzes are at most one every 30 seconds.
  - A "Buzzer ON / OFF" button and a "Test" button sit above My Profile in the sidebar (Admins only).
    The ON/OFF choice is remembered in this browser. Switching it OFF silences a sounding buzzer at once.
  - Dismissing or opening an unknown-face pop-up silences the buzzer.

It plays through the computer speakers. Browsers allow sound only after you have clicked the page once.

Run it from the frontend side (nothing to restart in the backend):
    py patch_buzzer.py

The folder defaults to your usual one. To override: set SAFESITE_FRONTEND.
Backups go into the step_buzzer_backup folder. If anything does not match, nothing is changed.
"""
import json
import os
import shutil
import sys

FRONTEND_DIR = os.environ.get("SAFESITE_FRONTEND", r"C:\Users\Lenovo\Construction_Safety-\frontend")
SRC = os.path.join(FRONTEND_DIR, "src")
PATHS = {
    "app": os.path.join(SRC, "App.tsx"),
    "protected": os.path.join(SRC, "components", "ProtectedRoute", "ProtectedRoute.tsx"),
    "sidebar": os.path.join(SRC, "components", "Sidebar", "Sidebar.tsx"),
    "banner": os.path.join(SRC, "components", "AccessAlertBanner", "AccessAlertBanner.tsx"),
}
BACKUP_DIR = os.path.join(FRONTEND_DIR, "step_buzzer_backup")

DATA = json.loads(r'''{"frontend_edits": {"app": [["app: import BuzzerProvider", "import { AuthProvider } from './context/AuthContext';", "import { AuthProvider } from './context/AuthContext';\nimport { BuzzerProvider } from './context/BuzzerContext';"], ["app: wrap the app in the buzzer", "    <AuthProvider>\n      <BrowserRouter>", "    <AuthProvider>\n      <BuzzerProvider>\n      <BrowserRouter>"], ["app: close the buzzer wrapper", "      </BrowserRouter>\n    </AuthProvider>", "      </BrowserRouter>\n      </BuzzerProvider>\n    </AuthProvider>"]], "protected": [["protected route: import buzzer alerts", "import { AccessAlertBanner } from '../AccessAlertBanner/AccessAlertBanner';", "import { AccessAlertBanner } from '../AccessAlertBanner/AccessAlertBanner';\nimport { BuzzerAlerts } from '../BuzzerAlerts/BuzzerAlerts';"], ["protected route: run buzzer alerts", "      <AccessAlertBanner />\n", "      <AccessAlertBanner />\n      <BuzzerAlerts />\n"]], "sidebar": [["sidebar: icons", "  UserCog,\n", "  UserCog,\n  Volume2,\n  VolumeX,\n"], ["sidebar: buzzer import", "import { useAuth } from '../../context/AuthContext';", "import { useAuth } from '../../context/AuthContext';\nimport { useBuzzer } from '../../context/BuzzerContext';"], ["sidebar: buzzer state", "  const { logout, user } = useAuth();\n", "  const { logout, user } = useAuth();\n  const { enabled: buzzerOn, setEnabled: setBuzzerOn, test: testBuzzer } = useBuzzer();\n"], ["sidebar: buzzer ON/OFF button", "        <NavLink\n          to=\"/profile\"", "        {user?.role === 'ADMIN' && (\n          <div className=\"flex items-center gap-2 mb-2\">\n            <button\n              type=\"button\"\n              onClick={() => setBuzzerOn(!buzzerOn)}\n              aria-pressed={buzzerOn}\n              title={buzzerOn ? 'Click to switch the buzzer off' : 'Click to switch the buzzer on'}\n              className={`flex-1 flex items-center justify-center gap-2 px-3 py-2 text-xs font-semibold rounded-xl border transition-colors ${\n                buzzerOn\n                  ? 'bg-amber-500/15 text-amber-300 border-amber-500/40 hover:bg-amber-500/25'\n                  : 'bg-slate-800/60 text-slate-400 border-slate-700/60 hover:bg-slate-800'\n              }`}\n            >\n              {buzzerOn ? <Volume2 className=\"w-3.5 h-3.5\" /> : <VolumeX className=\"w-3.5 h-3.5\" />}\n              Buzzer {buzzerOn ? 'ON' : 'OFF'}\n            </button>\n            <button\n              type=\"button\"\n              onClick={testBuzzer}\n              title=\"Play a short test sound\"\n              className=\"px-3 py-2 text-xs font-semibold rounded-xl border text-slate-300 hover:text-white bg-slate-800/60 hover:bg-slate-800 border-slate-700/60 transition-colors\"\n            >\n              Test\n            </button>\n          </div>\n        )}\n\n        <NavLink\n          to=\"/profile\""]], "banner": [["banner: import buzzer", "import { useAccessSocket } from '../../hooks/useAccessSocket';", "import { useAccessSocket } from '../../hooks/useAccessSocket';\nimport { useBuzzer } from '../../context/BuzzerContext';"], ["banner: sound the buzzer", "        beep();\n", "        buzz(10);\n"], ["banner: Review now silences the buzzer", "            setCurrent(null);\n            navigate('/access');", "            stop();\n            setCurrent(null);\n            navigate('/access');"], ["banner: dismiss silences the buzzer", "        onClick={() => setCurrent(null)}\n        aria-label=\"Dismiss\"", "        onClick={() => {\n          stop();\n          setCurrent(null);\n        }}\n        aria-label=\"Dismiss\""]]}, "frontend_blocks": {"banner": [["banner: use the shared buzzer instead of one beep", "  const beep = () => {", "  useAccessSocket(", "  const { buzz, stop } = useBuzzer();\n\n"]]}, "files": {"context/BuzzerContext.tsx": "import React, { createContext, useCallback, useContext, useEffect, useRef, useState, ReactNode } from 'react';\n\nconst STORAGE_KEY = 'safesite_buzzer_enabled';\nconst DEFAULT_BUZZ_SECONDS = 6;\nconst BEEP_MS = 220;\n\ninterface BuzzerContextType {\n  /** The ON/OFF switch. It is remembered in this browser. */\n  enabled: boolean;\n  setEnabled: (on: boolean) => void;\n  /** Sounds the buzzer for a few seconds (does nothing while the buzzer is switched off). */\n  buzz: (seconds?: number) => void;\n  /** Silences a buzzer that is sounding. */\n  stop: () => void;\n  /** Plays a short test sound, even while the buzzer is switched off. */\n  test: () => void;\n}\n\nconst BuzzerContext = createContext<BuzzerContextType | undefined>(undefined);\n\nexport const BuzzerProvider: React.FC<{ children: ReactNode }> = ({ children }) => {\n  const [enabled, setEnabledState] = useState<boolean>(() => {\n    try {\n      return localStorage.getItem(STORAGE_KEY) !== '0';\n    } catch {\n      return true;\n    }\n  });\n  const enabledRef = useRef<boolean>(enabled);\n  const audioRef = useRef<AudioContext | null>(null);\n  const sourceRef = useRef<{ oscillator: OscillatorNode; gain: GainNode } | null>(null);\n  const tickRef = useRef<number | undefined>(undefined);\n  const endRef = useRef<number | undefined>(undefined);\n\n  const getAudio = useCallback((): AudioContext | null => {\n    const Ctx = (window as any).AudioContext || (window as any).webkitAudioContext;\n    if (!Ctx) return null;\n    if (!audioRef.current) audioRef.current = new Ctx();\n    if (audioRef.current && audioRef.current.state === 'suspended') void audioRef.current.resume();\n    return audioRef.current;\n  }, []);\n\n  const stop = useCallback(() => {\n    window.clearInterval(tickRef.current);\n    window.clearTimeout(endRef.current);\n    tickRef.current = undefined;\n    endRef.current = undefined;\n    const source = sourceRef.current;\n    sourceRef.current = null;\n    if (source) {\n      try {\n        source.oscillator.stop();\n        source.gain.disconnect();\n      } catch {\n        // already stopped\n      }\n    }\n  }, []);\n\n  const play = useCallback(\n    (seconds: number) => {\n      stop();\n      try {\n        const audio = getAudio();\n        if (!audio) return;\n        const oscillator = audio.createOscillator();\n        const gain = audio.createGain();\n        oscillator.type = 'square';\n        gain.gain.value = 0;\n        oscillator.connect(gain);\n        gain.connect(audio.destination);\n        oscillator.start();\n        sourceRef.current = { oscillator, gain };\n\n        // Two-tone pulsing buzzer: tone, silence, other tone, silence...\n        let on = true;\n        let high = true;\n        const tick = () => {\n          const now = audio.currentTime;\n          if (on) {\n            oscillator.frequency.setValueAtTime(high ? 880 : 660, now);\n            gain.gain.setValueAtTime(0.12, now);\n            high = !high;\n          } else {\n            gain.gain.setValueAtTime(0, now);\n          }\n          on = !on;\n        };\n        tick();\n        tickRef.current = window.setInterval(tick, BEEP_MS);\n        endRef.current = window.setTimeout(stop, seconds * 1000);\n      } catch {\n        // Sound is optional; browsers may block it until the page has been clicked once.\n      }\n    },\n    [getAudio, stop]\n  );\n\n  const buzz = useCallback(\n    (seconds: number = DEFAULT_BUZZ_SECONDS) => {\n      if (enabledRef.current) play(seconds);\n    },\n    [play]\n  );\n\n  const test = useCallback(() => play(1.5), [play]);\n\n  const setEnabled = useCallback(\n    (on: boolean) => {\n      enabledRef.current = on;\n      setEnabledState(on);\n      try {\n        localStorage.setItem(STORAGE_KEY, on ? '1' : '0');\n      } catch {\n        // the switch still works for this visit\n      }\n      if (!on) stop();\n      else getAudio(); // this click lets the browser allow sound\n    },\n    [getAudio, stop]\n  );\n\n  // Browsers only allow sound after the person has clicked or tapped the page once.\n  useEffect(() => {\n    const unlock = () => {\n      getAudio();\n    };\n    window.addEventListener('pointerdown', unlock, { once: true });\n    return () => {\n      window.removeEventListener('pointerdown', unlock);\n      stop();\n    };\n  }, [getAudio, stop]);\n\n  return <BuzzerContext.Provider value={{ enabled, setEnabled, buzz, stop, test }}>{children}</BuzzerContext.Provider>;\n};\n\nexport const useBuzzer = (): BuzzerContextType => {\n  const context = useContext(BuzzerContext);\n  if (!context) {\n    throw new Error('useBuzzer must be used within a BuzzerProvider');\n  }\n  return context;\n};\n", "components/BuzzerAlerts/BuzzerAlerts.tsx": "import React, { useEffect, useRef } from 'react';\nimport { io } from 'socket.io-client';\nimport { useAuth } from '../../context/AuthContext';\nimport { useBuzzer } from '../../context/BuzzerContext';\nimport { Violation } from '../../types';\n\n// Same base as the Axios client, minus the /api/v1 suffix (Socket.IO connects at the server root)\nconst SOCKET_URL = ((import.meta as any).env?.VITE_API_BASE_URL || 'http://localhost:5000/api/v1').replace('/api/v1', '');\nconst VIOLATION_COOLDOWN_MS = 30000; // the camera can log many violations a minute; buzz at most this often\nconst VIOLATION_BUZZ_SECONDS = 4;\n\n/** Admin only: sounds the buzzer when a new HIGH or CRITICAL violation is detected. */\nexport const BuzzerAlerts: React.FC = () => {\n  const { user } = useAuth();\n  const { buzz } = useBuzzer();\n  const isAdmin = user?.role === 'ADMIN';\n  const lastBuzzRef = useRef<number>(0);\n\n  useEffect(() => {\n    if (!isAdmin) return undefined;\n    const token = localStorage.getItem('safesite_auth_token');\n    if (!token) return undefined;\n\n    const socket = io(SOCKET_URL, {\n      auth: { token },\n      transports: ['polling'],\n      reconnection: true,\n      reconnectionDelay: 2000,\n    });\n    socket.on('new_violation', (violation: Violation) => {\n      if (violation.riskLevel !== 'HIGH' && violation.riskLevel !== 'CRITICAL') return;\n      const now = Date.now();\n      if (now - lastBuzzRef.current < VIOLATION_COOLDOWN_MS) return;\n      lastBuzzRef.current = now;\n      buzz(VIOLATION_BUZZ_SECONDS);\n    });\n\n    return () => {\n      socket.disconnect();\n    };\n  }, [isAdmin, buzz]);\n\n  return null;\n};\n"}}''')


def read_file(path):
    if not os.path.exists(path):
        sys.exit("Could not find %s. Set SAFESITE_FRONTEND if your folder differs." % path)
    raw = open(path, "rb").read()
    bom = raw.startswith(b"\xef\xbb\xbf")
    try:
        text = raw.decode("utf-8-sig" if bom else "utf-8")
    except UnicodeDecodeError:
        sys.exit("%s is not saved as UTF-8. No changes were made." % path)
    return text.replace("\r\n", "\n"), ("utf-8-sig" if bom else "utf-8"), "\r\n" in text


def main():
    files = {key: read_file(path) for key, path in PATHS.items()}
    if os.path.exists(os.path.join(SRC, "context", "BuzzerContext.tsx")):
        print("Already patched. Nothing to do.")
        return
    if "UserCog" not in files["sidebar"][0]:
        sys.exit("The profile patch is not applied yet. Run patch_profile.py first.")

    problems = []
    texts = {}
    applied = []
    for key, (text, enc, crlf) in files.items():
        edits = [tuple(e) for e in DATA["frontend_edits"].get(key, [])]
        blocks = [tuple(b) for b in DATA["frontend_blocks"].get(key, [])]
        for name, old, new in edits:
            if text.count(old) != 1:
                problems.append("  - %s: expected 1 match, found %d" % (name, text.count(old)))
        for name, start, end, new in blocks:
            if text.count(start) != 1 or text.count(end) != 1 or text.find(end) < text.find(start):
                problems.append("  - %s: start/end not found exactly once" % name)
        texts[key] = text
    if problems:
        print("No changes were made. These edits did not match your files:")
        print("\n".join(problems))
        print("Send me this output and I will adjust the patch.")
        sys.exit(1)

    for key in files:
        text = texts[key]
        for name, old, new in [tuple(e) for e in DATA["frontend_edits"].get(key, [])]:
            text = text.replace(old, new)
            applied.append(name)
        for name, start, end, new in [tuple(b) for b in DATA["frontend_blocks"].get(key, [])]:
            i, j = text.find(start), text.find(end)
            text = text[:i] + new + text[j:]
            applied.append(name)
        texts[key] = text

    os.makedirs(BACKUP_DIR, exist_ok=True)
    for key, path in PATHS.items():
        text, enc, crlf = files[key]
        shutil.copy2(path, os.path.join(BACKUP_DIR, os.path.basename(path)))
        out = texts[key].replace("\n", "\r\n") if crlf else texts[key]
        with open(path, "wb") as f:
            f.write(out.encode(enc))

    for rel, content in DATA["files"].items():
        target = os.path.join(SRC, *rel.split("/"))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "wb") as f:
            f.write(content.encode("utf-8"))
        applied.append("NEW " + rel)

    for line in applied:
        print("  applied: " + line)
    print("")
    print("Done. The running frontend reloads by itself; refresh the browser page and click anywhere once.")
    print("Then use Buzzer ON/OFF and Test in the sidebar.")


if __name__ == "__main__":
    main()
