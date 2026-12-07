export interface AppTheme {
  key: "light" | "dark" | "beige" | "nord" | "dracula" | "forest";
  label: string;
  desc: string;
  scheme: "light" | "dark";
  color: string;
}

export const DEFAULT_THEME: AppTheme["key"] = "light";
export const THEME_STORAGE_KEY = "goulash_theme";

export const APP_THEMES: AppTheme[] = [
  {
    key: "light",
    label: "Светлая",
    desc: "Белый фон и высокий контраст для дневной работы",
    scheme: "light",
    color: "#ffffff",
  },
  {
    key: "dark",
    label: "Тёмная",
    desc: "Тёмно-синий фон, фиолетовый акцент (классическая)",
    scheme: "dark",
    color: "#0f172a",
  },
  {
    key: "beige",
    label: "Бежевая",
    desc: "Тёплые песочные тона, мягкий контраст для глаз",
    scheme: "light",
    color: "#f3ece0",
  },
  {
    key: "nord",
    label: "Северная",
    desc: "Спокойная холодная серо-голубая палитра Nord",
    scheme: "dark",
    color: "#88c0d0",
  },
  {
    key: "dracula",
    label: "Дракула",
    desc: "Тёмно-фиолетовая с яркими акцентами Dracula",
    scheme: "dark",
    color: "#bd93f9",
  },
  {
    key: "forest",
    label: "Лесная",
    desc: "Глубокая тёмно-зелёная палитра для вечера",
    scheme: "dark",
    color: "#23915a",
  },
];

export function getSavedTheme(): AppTheme["key"] {
  try {
    const val = localStorage.getItem(THEME_STORAGE_KEY);
    if (val && APP_THEMES.some((t) => t.key === val)) {
      return val as AppTheme["key"];
    }
  } catch {
    // Ignore storage restriction
  }
  return DEFAULT_THEME;
}

export function applyTheme(themeKey: AppTheme["key"]): void {
  document.documentElement.setAttribute("data-theme", themeKey);
  try {
    localStorage.setItem(THEME_STORAGE_KEY, themeKey);
  } catch {
    // Ignore storage restriction
  }
}
