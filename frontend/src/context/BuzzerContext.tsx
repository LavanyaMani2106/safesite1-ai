import React, { createContext, useCallback, useContext, useEffect, useRef, useState, ReactNode } from 'react';

const STORAGE_KEY = 'safesite_buzzer_enabled';
const DEFAULT_BUZZ_SECONDS = 6;
const BEEP_MS = 220;

interface BuzzerContextType {
  /** The ON/OFF switch. It is remembered in this browser. */
  enabled: boolean;
  setEnabled: (on: boolean) => void;
  /** Sounds the buzzer for a few seconds (does nothing while the buzzer is switched off). */
  buzz: (seconds?: number) => void;
  /** Silences a buzzer that is sounding. */
  stop: () => void;
  /** Plays a short test sound, even while the buzzer is switched off. */
  test: () => void;
}

const BuzzerContext = createContext<BuzzerContextType | undefined>(undefined);

export const BuzzerProvider: React.FC<{ children: ReactNode }> = ({ children }) => {
  const [enabled, setEnabledState] = useState<boolean>(() => {
    try {
      return localStorage.getItem(STORAGE_KEY) !== '0';
    } catch {
      return true;
    }
  });
  const enabledRef = useRef<boolean>(enabled);
  const audioRef = useRef<AudioContext | null>(null);
  const sourceRef = useRef<{ oscillator: OscillatorNode; gain: GainNode } | null>(null);
  const tickRef = useRef<number | undefined>(undefined);
  const endRef = useRef<number | undefined>(undefined);

  const getAudio = useCallback((): AudioContext | null => {
    const Ctx = (window as any).AudioContext || (window as any).webkitAudioContext;
    if (!Ctx) return null;
    if (!audioRef.current) audioRef.current = new Ctx();
    if (audioRef.current && audioRef.current.state === 'suspended') void audioRef.current.resume();
    return audioRef.current;
  }, []);

  const stop = useCallback(() => {
    window.clearInterval(tickRef.current);
    window.clearTimeout(endRef.current);
    tickRef.current = undefined;
    endRef.current = undefined;
    const source = sourceRef.current;
    sourceRef.current = null;
    if (source) {
      try {
        source.oscillator.stop();
        source.gain.disconnect();
      } catch {
        // already stopped
      }
    }
  }, []);

  const play = useCallback(
    (seconds: number) => {
      stop();
      try {
        const audio = getAudio();
        if (!audio) return;
        const oscillator = audio.createOscillator();
        const gain = audio.createGain();
        oscillator.type = 'square';
        gain.gain.value = 0;
        oscillator.connect(gain);
        gain.connect(audio.destination);
        oscillator.start();
        sourceRef.current = { oscillator, gain };

        // Two-tone pulsing buzzer: tone, silence, other tone, silence...
        let on = true;
        let high = true;
        const tick = () => {
          const now = audio.currentTime;
          if (on) {
            oscillator.frequency.setValueAtTime(high ? 880 : 660, now);
            gain.gain.setValueAtTime(0.12, now);
            high = !high;
          } else {
            gain.gain.setValueAtTime(0, now);
          }
          on = !on;
        };
        tick();
        tickRef.current = window.setInterval(tick, BEEP_MS);
        endRef.current = window.setTimeout(stop, seconds * 1000);
      } catch {
        // Sound is optional; browsers may block it until the page has been clicked once.
      }
    },
    [getAudio, stop]
  );

  const buzz = useCallback(
    (seconds: number = DEFAULT_BUZZ_SECONDS) => {
      if (enabledRef.current) play(seconds);
    },
    [play]
  );

  const test = useCallback(() => play(1.5), [play]);

  const setEnabled = useCallback(
    (on: boolean) => {
      enabledRef.current = on;
      setEnabledState(on);
      try {
        localStorage.setItem(STORAGE_KEY, on ? '1' : '0');
      } catch {
        // the switch still works for this visit
      }
      if (!on) stop();
      else getAudio(); // this click lets the browser allow sound
    },
    [getAudio, stop]
  );

  // Browsers only allow sound after the person has clicked or tapped the page once.
  useEffect(() => {
    const unlock = () => {
      getAudio();
    };
    window.addEventListener('pointerdown', unlock, { once: true });
    return () => {
      window.removeEventListener('pointerdown', unlock);
      stop();
    };
  }, [getAudio, stop]);

  return <BuzzerContext.Provider value={{ enabled, setEnabled, buzz, stop, test }}>{children}</BuzzerContext.Provider>;
};

export const useBuzzer = (): BuzzerContextType => {
  const context = useContext(BuzzerContext);
  if (!context) {
    throw new Error('useBuzzer must be used within a BuzzerProvider');
  }
  return context;
};
