import assert from "node:assert/strict";
import test from "node:test";
import { countryName, guessCountry } from "../src/lib/country";
import { formatRuntime } from "../src/lib/format";
import { movieDetailsSchema } from "../src/lib/types";

test("country guess prefers a stated country, then an implied one", () => {
  assert.equal(guessCountry(["en-GB", "en"]), "GB");
  assert.equal(guessCountry(["fr", "en-CA"]), "CA");
  assert.equal(guessCountry(["km"]), "KH");
  assert.equal(guessCountry(["zh-Hant-TW"]), "TW");
  assert.equal(guessCountry([]), "US");
  assert.equal(guessCountry(["not a language"]), "US");
  assert.equal(countryName("KH"), "Cambodia");
});

test("runtime reads naturally", () => {
  assert.equal(formatRuntime(148), "2h 28m");
  assert.equal(formatRuntime(120), "2h");
  assert.equal(formatRuntime(45), "45m");
});

test("details only accept TMDB links and images", () => {
  const details = {
    movie: { id: "1", title: "Film" },
    directors: [],
    cast: [],
    ratingCount: 0,
    similar: [],
    country: "US",
    countries: [],
    watchStatus: "available",
    watch: {
      link: "https://www.themoviedb.org/movie/1/watch",
      stream: [{ name: "Netflix" }],
      free: [],
      rent: [],
      buy: [],
    },
  };
  assert.ok(movieDetailsSchema.safeParse(details).success);
  for (const bad of [
    { watch: { ...details.watch, link: "javascript:alert(1)" } },
    { cast: [{ name: "A", photoUrl: "https://evil.example/a.jpg" }] },
    { watchStatus: "maybe" },
    { trailerKey: "../../evil" },
  ])
    assert.ok(!movieDetailsSchema.safeParse({ ...details, ...bad }).success);
});
