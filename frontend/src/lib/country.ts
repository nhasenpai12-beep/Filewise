export const DEFAULT_COUNTRY = "US";
export const COUNTRY_CODE = /^[A-Z]{2}$/;
const storageKey = "framewise:country:v1";

/** The visitor's likely country, from their browser languages ("en-GB" → GB). */
export function guessCountry(languages: readonly string[]): string {
  const locales = languages.flatMap((language) => {
    try {
      return [new Intl.Locale(language)];
    } catch {
      return [];
    }
  });
  const regions = [
    ...locales.map((locale) => locale.region), // a stated country beats
    ...locales.map((locale) => locale.maximize().region), // an implied one
  ];
  return (
    regions.find((region) => region && COUNTRY_CODE.test(region)) ??
    DEFAULT_COUNTRY
  );
}

export function loadCountry(): string {
  try {
    const saved = localStorage.getItem(storageKey);
    if (saved && COUNTRY_CODE.test(saved)) return saved;
  } catch {
    /* Storage is optional. */
  }
  return guessCountry(navigator.languages);
}

export function saveCountry(country: string) {
  try {
    localStorage.setItem(storageKey, country);
  } catch {
    /* The choice still holds until the page closes. */
  }
}

const names = new Intl.DisplayNames(["en"], { type: "region" });
export const countryName = (code: string) => names.of(code) ?? code;
