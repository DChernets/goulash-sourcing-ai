import { MapPin } from "lucide-react";
import { type KeyboardEvent, useEffect, useRef, useState } from "react";
import { suggestCities } from "../api";
import type { CitySuggestion } from "../types";

const POPULAR_RU_CITIES: CitySuggestion[] = [
  { city: "Москва", region: "г. Москва" },
  { city: "Санкт-Петербург", region: "г. Санкт-Петербург" },
  { city: "Екатеринбург", region: "Свердловская обл." },
  { city: "Казань", region: "Респ. Татарстан" },
  { city: "Новосибирск", region: "Новосибирская обл." },
  { city: "Краснодар", region: "Краснодарский край" },
  { city: "Нижний Новгород", region: "Нижегородская обл." },
  { city: "Самара", region: "Самарская обл." },
];

interface CityAutocompleteProps {
  id?: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  required?: boolean;
  minLength?: number;
  withIcon?: boolean;
  inputClassName?: string;
}

export function CityAutocomplete({
  id,
  value,
  onChange,
  placeholder = "Москва",
  required = false,
  minLength,
  withIcon = true,
  inputClassName = "",
}: CityAutocompleteProps) {
  const [open, setOpen] = useState(false);
  const [suggestions, setSuggestions] = useState<CitySuggestion[]>(POPULAR_RU_CITIES);
  const [activeIndex, setActiveIndex] = useState(-1);
  const wrapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  useEffect(() => {
    if (!open) return;
    const trimmed = value.trim();
    if (trimmed.length < 2) {
      const low = trimmed.toLowerCase();
      setSuggestions(
        low
          ? POPULAR_RU_CITIES.filter((c) => c.city.toLowerCase().includes(low))
          : POPULAR_RU_CITIES,
      );
      setActiveIndex(-1);
      return;
    }

    let cancelled = false;
    const timer = window.setTimeout(() => {
      void suggestCities(trimmed)
        .then((res) => {
          if (cancelled) return;
          if (res.cities.length > 0) {
            setSuggestions(res.cities);
          } else {
            const low = trimmed.toLowerCase();
            setSuggestions(
              POPULAR_RU_CITIES.filter((c) => c.city.toLowerCase().includes(low)),
            );
          }
          setActiveIndex(-1);
        })
        .catch(() => {
          if (!cancelled) {
            setSuggestions([]);
          }
        });
    }, 220);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [value, open]);

  const chooseCity = (cityName: string) => {
    onChange(cityName);
    setOpen(false);
    setActiveIndex(-1);
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (!open || suggestions.length === 0) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActiveIndex((prev) => (prev + 1) % suggestions.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActiveIndex((prev) => (prev <= 0 ? suggestions.length - 1 : prev - 1));
    } else if (e.key === "Enter" && activeIndex >= 0 && suggestions[activeIndex]) {
      e.preventDefault();
      chooseCity(suggestions[activeIndex].city);
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  };

  return (
    <div className="relative" ref={wrapRef}>
      {withIcon ? (
        <MapPin className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-[var(--text-dim)]" />
      ) : null}
      <input
        id={id}
        type="text"
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={open && suggestions.length > 0}
        autoComplete="off"
        required={required}
        minLength={minLength}
        value={value}
        onFocus={() => setOpen(true)}
        onChange={(e) => {
          onChange(e.target.value);
          setOpen(true);
        }}
        onKeyDown={handleKeyDown}
        placeholder={placeholder}
        className={`w-full rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] py-2 pr-3 ${
          withIcon ? "pl-9" : "pl-2.5"
        } text-sm text-[var(--text)] placeholder:text-[var(--text-dim)] focus:border-[var(--primary)] focus:bg-[var(--card-bg)] focus:outline-none ${inputClassName}`}
      />

      {open && suggestions.length > 0 ? (
        <div
          role="listbox"
          className="absolute right-0 left-0 top-full z-50 mt-1 max-h-56 overflow-y-auto rounded-xl border border-[var(--card-border)] bg-[var(--card-bg)] p-1 shadow-[0_12px_28px_var(--shadow)]"
        >
          {suggestions.map((s, idx) => {
            const active = idx === activeIndex;
            return (
              <button
                key={s.city}
                type="button"
                role="option"
                aria-selected={active}
                onMouseDown={(e) => {
                  e.preventDefault();
                  chooseCity(s.city);
                }}
                className={`flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs transition ${
                  active
                    ? "bg-[var(--primary-soft)] font-semibold text-[var(--c-link)]"
                    : "text-[var(--text)] hover:bg-[var(--veil)]"
                }`}
              >
                <span className="truncate font-medium">{s.city}</span>
                {s.region ? (
                  <span className="shrink-0 text-[11px] text-[var(--text-dim)]">{s.region}</span>
                ) : null}
              </button>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}
