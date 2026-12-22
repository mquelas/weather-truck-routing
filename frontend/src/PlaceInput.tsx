import { useEffect, useId, useState } from "react";
import { searchPlaces } from "./api";
import type { Place } from "./types";

interface Props {
  label: string;
  value: Place;
  onChange: (place: Place) => void;
}

export function PlaceInput({ label, value, onChange }: Props) {
  const id = useId();
  const [options, setOptions] = useState<Required<Place>[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const picked = value.lat !== undefined;

  useEffect(() => {
    if (picked || value.label.trim().length < 3) return setOptions([]);
    const controller = new AbortController();
    const timer = setTimeout(() => {
      searchPlaces(value.label.trim(), controller.signal)
        .then((places) => {
          setOptions(places);
          setActive(-1);
        })
        .catch(() => {}); // Typed text still works: the server resolves it on submit.
    }, 250);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [value.label, picked]);

  const pick = (place: Required<Place>) => {
    onChange(place);
    setOpen(false);
  };
  const expanded = open && options.length > 0;

  return (
    <div className="field place">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        value={value.label}
        required
        autoComplete="off"
        placeholder="City or address"
        role="combobox"
        aria-expanded={expanded}
        aria-controls={`${id}-list`}
        aria-activedescendant={expanded && active >= 0 ? `${id}-${active}` : undefined}
        onChange={(e) => {
          onChange({ label: e.target.value });
          setOpen(true);
        }}
        onFocus={(e) => e.target.select()}
        onBlur={() => setOpen(false)}
        onKeyDown={(e) => {
          if (!expanded) return;
          if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            e.preventDefault();
            const move = e.key === "ArrowDown" ? 1 : -1;
            setActive((active + move + options.length) % options.length);
          } else if (e.key === "Enter" && active >= 0) {
            e.preventDefault();
            pick(options[active]);
          } else if (e.key === "Escape") setOpen(false);
        }}
      />
      {expanded && (
        <ul id={`${id}-list`} role="listbox" aria-label={label}>
          {options.map((place, index) => (
            <li
              key={place.label}
              id={`${id}-${index}`}
              role="option"
              aria-selected={index === active}
              onMouseDown={(e) => {
                e.preventDefault(); // Keep focus, so blur does not close the list first.
                pick(place);
              }}
            >
              {place.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
