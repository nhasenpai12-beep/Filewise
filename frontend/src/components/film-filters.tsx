"use client";

import { useEffect, useState, type ReactNode } from "react";
import Image from "next/image";
import { ChevronDown, ListFilter } from "lucide-react";
import { countryName, saveCountry } from "@/lib/country";
import {
  clearedFilters,
  DECADES,
  describeFilters,
  GENRES,
  RUNTIMES,
  saveServices,
} from "@/lib/filters";
import { formatGenre, formatRuntime } from "@/lib/format";
import { servicesSchema, type Filters, type Services } from "@/lib/types";

const toggle = (list: string[], item: string) =>
  list.includes(item) ? list.filter((i) => i !== item) : [...list, item];
const optional = (value: string) => (value ? Number(value) : undefined);

export function FilmFilters({
  filters,
  onChange,
  isDemo,
  disabled,
}: {
  filters: Filters;
  onChange: (filters: Filters) => void;
  isDemo: boolean;
  disabled: boolean;
}) {
  const [open, setOpen] = useState(false);
  const active = describeFilters(filters);

  function change(next: Partial<Filters>) {
    onChange({ ...filters, ...next });
    if (next.services) saveServices(next.services);
    if (next.country) saveCountry(next.country);
  }

  return (
    <details
      className="mt-4 border border-field-edge"
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary className="flex min-h-12 items-center gap-3 px-4 py-2">
        <ListFilter
          size={17}
          strokeWidth={1.5}
          className="shrink-0 text-muted"
          aria-hidden="true"
        />
        <span>Filters</span>
        <span className="min-w-0 flex-1 truncate text-sm text-muted">
          {active.length > 0 ? active.join(", ") : "None"}
        </span>
        <ChevronDown
          size={16}
          className="disclosure-chevron shrink-0 text-muted"
          aria-hidden="true"
        />
      </summary>
      <fieldset
        disabled={disabled}
        className="space-y-6 border-t border-rule px-4 pt-5 pb-6"
      >
        <legend className="sr-only">Filter recommendations</legend>
        <fieldset>
          <legend className="mb-3 text-sm text-muted">
            Genres (any of these)
          </legend>
          <div className="flex flex-wrap gap-2">
            {GENRES.map((genre) => (
              <CheckChip
                key={genre}
                checked={filters.genres.includes(genre)}
                onChange={() =>
                  change({ genres: toggle(filters.genres, genre) })
                }
              >
                {formatGenre(genre)}
              </CheckChip>
            ))}
          </div>
        </fieldset>
        <div className="grid gap-4 sm:grid-cols-3">
          <Choice
            label="Released from"
            value={filters.yearFrom}
            onChange={(value) => change({ yearFrom: optional(value) })}
          >
            <option value="">Any time</option>
            {DECADES.map((decade) => (
              <option
                key={decade}
                value={decade}
                disabled={decade > (filters.yearTo ?? Infinity)}
              >
                {decade}s
              </option>
            ))}
          </Choice>
          <Choice
            label="Released up to"
            value={filters.yearTo}
            onChange={(value) => change({ yearTo: optional(value) })}
          >
            <option value="">Any time</option>
            {DECADES.map((decade) => (
              <option
                key={decade}
                value={decade + 9}
                disabled={decade < (filters.yearFrom ?? 0)}
              >
                {decade}s
              </option>
            ))}
          </Choice>
          {!isDemo && (
            <Choice
              label="Length"
              value={filters.maxRuntime}
              onChange={(value) => change({ maxRuntime: optional(value) })}
            >
              <option value="">Any length</option>
              {RUNTIMES.map((minutes) => (
                <option key={minutes} value={minutes}>
                  Up to {formatRuntime(minutes)}
                </option>
              ))}
            </Choice>
          )}
        </div>
        {!isDemo && open && (
          <ServicePicker filters={filters} onChange={change} />
        )}
        {active.length > 0 && (
          <button
            type="button"
            className="btn btn--quiet btn--small"
            onClick={() => change(clearedFilters(filters))}
          >
            Clear filters
          </button>
        )}
      </fieldset>
    </details>
  );
}

function ServicePicker({
  filters,
  onChange,
}: {
  filters: Filters;
  onChange: (next: Partial<Filters>) => void;
}) {
  const { country } = filters;
  const [data, setData] = useState<Services | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    fetch(`/api/services?country=${country}`, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error("Services request failed");
        setData(servicesSchema.parse(await response.json()));
        setFailed(false);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [country]);

  if (failed)
    return (
      <p role="alert" className="text-sm text-muted">
        Streaming services couldn’t be loaded. Close and reopen the filters to
        try again.
      </p>
    );
  if (!data)
    return <p className="text-sm text-muted">Loading streaming services…</p>;
  if (data.countries.length === 0)
    return (
      <p className="text-sm text-muted">
        Streaming listings haven’t been collected yet.
      </p>
    );
  const countries = [...new Set([...data.countries, country])].sort((a, b) =>
    countryName(a).localeCompare(countryName(b)),
  );
  // A remembered service stays visible even where nobody lists it.
  const listed = new Set(data.services.map((service) => service.name));
  const services = [
    ...data.services,
    ...filters.services
      .filter((name) => !listed.has(name))
      .map((name) => ({ name, logoUrl: null })),
  ];
  return (
    <div className="space-y-4">
      <div className="sm:max-w-xs">
        <Choice
          label="Your country"
          value={country}
          onChange={(code) => onChange({ country: code, services: [] })}
        >
          {countries.map((code) => (
            <option key={code} value={code}>
              {countryName(code)}
            </option>
          ))}
        </Choice>
      </div>
      <fieldset disabled={data.country !== country}>
        <legend className="mb-3 text-sm text-muted">
          Only films I can stream on
        </legend>
        {services.length === 0 ? (
          <p className="text-sm">No services are listed in this country.</p>
        ) : (
          <div className="flex flex-wrap gap-2">
            {services.map(({ name, logoUrl }) => (
              <CheckChip
                key={name}
                checked={filters.services.includes(name)}
                onChange={() =>
                  onChange({ services: toggle(filters.services, name) })
                }
              >
                {logoUrl && (
                  <Image
                    src={logoUrl}
                    alt=""
                    width={22}
                    height={22}
                    unoptimized
                  />
                )}
                {name}
              </CheckChip>
            ))}
          </div>
        )}
      </fieldset>
      <p className="text-sm text-muted">
        Listings from JustWatch
        {data.checked && `, checked ${formatDay(data.checked)}`}. They change
        often, so a film’s details show today’s.
      </p>
    </div>
  );
}

const formatDay = (date: string) =>
  new Date(`${date.slice(0, 10)}T00:00:00Z`).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });

function CheckChip({
  checked,
  onChange,
  children,
}: {
  checked: boolean;
  onChange: () => void;
  children: ReactNode;
}) {
  return (
    <label className="check-chip">
      <input
        type="checkbox"
        className="sr-only"
        checked={checked}
        onChange={onChange}
      />
      {children}
    </label>
  );
}

function Choice({
  label,
  value,
  onChange,
  children,
}: {
  label: string;
  value: string | number | undefined;
  onChange: (value: string) => void;
  children: ReactNode;
}) {
  return (
    <label className="block">
      <span className="mb-2 block text-sm text-muted">{label}</span>
      <span className="relative block">
        <select
          className="field appearance-none pr-10 pl-4"
          value={value ?? ""}
          onChange={(event) => onChange(event.target.value)}
        >
          {children}
        </select>
        <ChevronDown
          size={16}
          className="pointer-events-none absolute top-4 right-4 text-muted"
          aria-hidden="true"
        />
      </span>
    </label>
  );
}
