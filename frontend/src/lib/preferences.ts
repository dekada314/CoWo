export type Preferences = {
  animateSignals: boolean;
  graphLabels: boolean;
  enterToSend: boolean;
};

export const defaultPreferences: Preferences = {
  animateSignals: true,
  graphLabels: false,
  enterToSend: true,
};

export function readPreferences(): Preferences {
  try {
    const value = JSON.parse(localStorage.getItem("cowo.interface") ?? "{}");
    return Object.fromEntries(Object.entries(defaultPreferences).map(([key, fallback]) => [key, typeof value?.[key] === "boolean" ? value[key] : fallback])) as Preferences;
  } catch {
    return defaultPreferences;
  }
}

export function savePreferences(value: Preferences) {
  try { localStorage.setItem("cowo.interface", JSON.stringify(value)); } catch { }
}
