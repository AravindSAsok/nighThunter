import { create } from "zustand";

export interface Toast {
  id: number;
  text: string;
}

interface UiState {
  theme: "dark" | "light";
  paletteOpen: boolean;
  toasts: Toast[];
  setTheme: (theme: "dark" | "light") => void;
  toggleTheme: () => void;
  setPalette: (open: boolean) => void;
  toast: (text: string) => void;
  dismiss: (id: number) => void;
}

let toastId = 0;

function storedTheme(): "dark" | "light" {
  const value = typeof localStorage !== "undefined" ? localStorage.getItem("nh-theme") : null;
  return value === "light" ? "light" : "dark";
}

export function applyTheme(theme: "dark" | "light") {
  document.documentElement.dataset.theme = theme;
  localStorage.setItem("nh-theme", theme);
}

export const useUi = create<UiState>((set, get) => ({
  theme: storedTheme(),
  paletteOpen: false,
  toasts: [],
  setTheme: (theme) => {
    applyTheme(theme);
    set({ theme });
  },
  toggleTheme: () => get().setTheme(get().theme === "dark" ? "light" : "dark"),
  setPalette: (paletteOpen) => set({ paletteOpen }),
  toast: (text) => {
    const id = ++toastId;
    set({ toasts: [...get().toasts, { id, text }] });
    window.setTimeout(() => get().dismiss(id), 4200);
  },
  dismiss: (id) => set({ toasts: get().toasts.filter((item) => item.id !== id) }),
}));
