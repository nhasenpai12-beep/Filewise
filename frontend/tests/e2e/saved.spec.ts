import { expect, test, type Page } from "@playwright/test";

const film = (id: string, title: string) => ({
  id,
  title,
  year: 2016,
  genres: ["Drama"],
  posterUrl: "/artwork/arrival.svg",
});
const FILMS = [film("1", "First"), film("2", "Second"), film("3", "Third")];
type Saved = {
  ratings: Record<string, number>;
  watchlist: string[];
  hidden?: string[];
};

/** A stand-in for the service: remembers films the way the database does. */
async function connect(page: Page, saved: Saved) {
  const requests: Record<string, unknown>[] = [];
  const calls: string[] = [];
  const answer = () => ({
    ratings: Object.entries(saved.ratings).map(([id, rating]) => ({
      movie: FILMS.find((movie) => movie.id === id),
      rating,
    })),
    watchlist: saved.watchlist.map((id) => FILMS.find((m) => m.id === id)),
    hidden: (saved.hidden ?? []).map((id) => FILMS.find((m) => m.id === id)),
  });
  await page.route(/\/api\/me/, (route) => {
    const request = route.request();
    const [list, id] = new URL(request.url()).pathname.split("/").slice(3);
    const method = request.method();
    calls.push(`${method} ${[list, id].filter(Boolean).join("/")}`.trim());
    if (method === "POST")
      for (const item of request.postDataJSON().ratings)
        saved.ratings[item.movieId] ??= item.rating;
    else if (method === "PUT" && list === "ratings")
      saved.ratings[id] = request.postDataJSON().rating;
    else if (method === "PUT" && list === "hidden")
      saved.hidden = [id, ...(saved.hidden ?? [])];
    else if (method === "PUT") saved.watchlist.unshift(id);
    else if (method === "DELETE" && !list)
      Object.assign(saved, { ratings: {}, watchlist: [] });
    else if (method === "DELETE" && list === "ratings")
      delete saved.ratings[id];
    else if (method === "DELETE" && list === "hidden")
      saved.hidden = saved.hidden?.filter((other) => other !== id);
    else if (method === "DELETE")
      saved.watchlist = saved.watchlist.filter((other) => other !== id);
    return method === "GET" || method === "POST"
      ? route.fulfill({ json: answer() })
      : route.fulfill({ status: 204 });
  });
  await page.route("**/api/movies?**", (route) => {
    const q = new URL(route.request().url()).searchParams.get("q")!;
    const fuzzy = q === "Frist";
    return route.fulfill({
      json: { items: fuzzy ? [FILMS[0]] : FILMS, fuzzy },
    });
  });
  await page.route("**/api/services?**", (route) => {
    const country = new URL(route.request().url()).searchParams.get("country")!;
    return route.fulfill({
      json: {
        country,
        countries: ["GB", "US"],
        checked: "2026-12-17",
        services: [
          { name: country === "GB" ? "Brit Player" : "Yank Flix", films: 9 },
        ],
      },
    });
  });
  await page.route("**/api/recommendations", (route) => {
    const body = route.request().postDataJSON();
    requests.push(body);
    const nothing = body.filters.maxRuntime === 90;
    return route.fulfill({
      json: {
        seedMovies: body.seedMovieIds.map((id: string) =>
          FILMS.find((movie) => movie.id === id),
        ),
        requestedMethod: body.method,
        appliedMethod: body.method,
        isDemo: false,
        items: nothing
          ? []
          : FILMS.filter((movie) => !body.seedMovieIds.includes(movie.id)).map(
              (movie, i) => ({ movie, rank: i + 1, reasons: ["Drama"] }),
            ),
      },
    });
  });
  return { requests, calls };
}

async function choose(page: Page, label: string, title: string) {
  await page.getByRole("combobox", { name: label }).fill(title);
  await page.getByRole("option", { name: new RegExp(title) }).click();
}
const recommend = (page: Page) =>
  page.getByRole("button", { name: "Recommend movies" }).click();

test.describe("connected service", () => {
  test.use({ baseURL: "http://localhost:3101", locale: "en-GB" });

  test("a watchlist is kept, and everything can be deleted", async ({
    page,
  }) => {
    const saved: Saved = { ratings: {}, watchlist: [] };
    await connect(page, saved);
    await page.goto("/");
    await choose(page, "A movie you love", "First");
    await recommend(page);
    const save = page.getByRole("button", { name: "Watchlist: Third" });
    await save.click();
    await expect(save).toHaveAttribute("aria-pressed", "true");
    await page.getByRole("button", { name: "Rate Second: 4 stars" }).click();
    await expect
      .poll(() => saved)
      .toEqual({ ratings: { 2: 4 }, watchlist: ["3"] });

    await page.reload();
    const list = page.getByRole("region", { name: "Your watchlist" });
    await expect(list.getByText("Third")).toBeVisible();
    await list.getByRole("button", { name: "Remove Third" }).click();
    await expect(list).toHaveCount(0);

    await page.getByRole("button", { name: "Delete my saved data" }).click();
    await page.getByRole("button", { name: "Yes, delete everything" }).click();
    await expect.poll(() => saved).toEqual({ ratings: {}, watchlist: [] });
    await expect(page.getByText("1 rated")).toHaveCount(0);
  });

  test("a film marked not interested goes, is replaced, and can return", async ({
    page,
  }) => {
    const saved: Saved = { ratings: {}, watchlist: [] };
    const { requests } = await connect(page, saved);
    await page.goto("/");
    await choose(page, "A movie you love", "First");
    await recommend(page);
    const second = page.getByRole("heading", { name: "Second" });
    await expect(second).toBeVisible();
    const replacement = film("4", "Fourth");
    await page.route("**/api/recommendations", (route) => {
      const body = route.request().postDataJSON();
      requests.push(body);
      return route.fulfill({
        json: {
          seedMovies: [FILMS[0]],
          requestedMethod: "hybrid",
          appliedMethod: "hybrid",
          isDemo: false,
          items: [FILMS[2], replacement].map((movie, i) => ({
            movie,
            rank: i + 1,
            reasons: ["Drama"],
          })),
        },
      });
    });
    const hide = page.getByRole("button", { name: "Not interested: Second" });
    await hide.click();
    await expect(second).toHaveCount(0);
    await expect(page.getByRole("heading", { name: "Fourth" })).toBeVisible();
    expect(requests.at(-1)!.hiddenMovieIds).toEqual(["2"]);
    await expect.poll(() => saved.hidden).toEqual(["2"]);

    await page.getByRole("button", { name: "Undo" }).click();
    await expect(second).toBeVisible();
    await expect.poll(() => saved.hidden).toEqual([]);

    await hide.click();
    await expect.poll(() => saved.hidden).toEqual(["2"]);
    await page.reload();
    await page.getByText("Films you’re not interested in (1)").click();
    await page.getByRole("button", { name: "Show Second again" }).click();
    await expect.poll(() => saved.hidden).toEqual([]);
    await expect(page.getByText("not interested in (")).toHaveCount(0);
  });

  test("ratings from before the database are brought along once", async ({
    page,
  }) => {
    const { calls } = await connect(page, { ratings: { 2: 5 }, watchlist: [] });
    await page.goto("/");
    await page.evaluate(() =>
      localStorage.setItem(
        "framewise:ratings:v1",
        JSON.stringify([
          { movieId: "2", title: "Second", rating: 1 },
          { movieId: "3", title: "Third", rating: 3 },
        ]),
      ),
    );
    await page.reload();
    await expect(page.getByText("2 rated")).toBeVisible();
    await page.reload();
    await expect(page.getByText("2 rated")).toBeVisible();
    expect(calls.filter((call) => call.startsWith("POST"))).toHaveLength(1);
  });

  test("old ratings stay put when bringing them along fails", async ({
    page,
  }) => {
    await page.route(/\/api\/me/, (route) =>
      route.fulfill({ status: 502, json: {} }),
    );
    await page.addInitScript(() =>
      localStorage.setItem(
        "framewise:ratings:v1",
        JSON.stringify([{ movieId: "3", title: "Third", rating: 3 }]),
      ),
    );
    await page.goto("/");
    await expect(page.locator("main").getByRole("alert")).toContainText(
      "couldn’t load your saved",
    );
    await expect(page.getByText("1 rated")).toBeVisible();
    expect(
      await page.evaluate(() => localStorage.getItem("framewise:ratings:v1")),
    ).toContain("Third");
  });

  test("a failed save is undone with a message", async ({ page }) => {
    await connect(page, { ratings: {}, watchlist: [] });
    await page.goto("/");
    await choose(page, "A movie you love", "First");
    await recommend(page);
    const save = page.getByRole("button", { name: "Watchlist: Third" });
    await expect(save).toBeVisible();
    await page.route(/\/api\/me\/watchlist/, (route) =>
      route.fulfill({ status: 502, json: {} }),
    );
    await save.click();
    await expect(page.locator("main").getByRole("alert")).toContainText(
      "undone",
    );
    await expect(save).toHaveAttribute("aria-pressed", "false");
  });

  test("several films, and a guess at a misspelled one", async ({ page }) => {
    const { requests } = await connect(page, { ratings: {}, watchlist: [] });
    await page.goto("/");
    await page
      .getByRole("combobox", { name: "A movie you love" })
      .fill("Frist");
    await expect(page.getByText("No exact match. Did you mean:")).toBeVisible();
    await page.getByRole("option", { name: /First/ }).click();
    await page.getByRole("button", { name: "Add another film" }).click();
    await choose(page, "Second movie you love", "Third");
    await recommend(page);
    await expect(
      page.getByRole("heading", { name: "Because you chose First and Third" }),
    ).toBeVisible();
    expect(requests[0].seedMovieIds).toEqual(["1", "3"]);
    await page.getByRole("button", { name: "Remove second movie" }).click();
    await recommend(page);
    await expect(
      page.getByRole("heading", {
        name: "Because you chose First",
        exact: true,
      }),
    ).toBeVisible();
  });

  test("filters reach the service, services are remembered, and dead ends clear", async ({
    page,
  }) => {
    const { requests } = await connect(page, { ratings: {}, watchlist: [] });
    await page.goto("/");
    const filters = page.getByText("Filters", { exact: true });
    await filters.click();
    await page
      .getByRole("checkbox", { name: "Brit Player" })
      .check({ force: true });
    await page.reload();
    await expect(page.getByText("On Brit Player")).toBeVisible();
    await filters.click();
    await page.getByRole("checkbox", { name: "Comedy" }).check({ force: true });
    await page.getByLabel("Released from").selectOption("1990s");
    await page.getByLabel("Released up to").selectOption("2000s");
    await page.getByLabel("Length").selectOption("Up to 1h 30m");
    await choose(page, "A movie you love", "First");
    await recommend(page);
    await expect(
      page.getByText("No films fit all of your filters."),
    ).toBeVisible();
    expect(requests[0].filters).toEqual({
      genres: ["Comedy"],
      yearFrom: 1990,
      yearTo: 2009,
      maxRuntime: 90,
      country: "GB",
      services: ["Brit Player"],
    });
    await page
      .getByRole("button", { name: "Clear filters and search again" })
      .click();
    await expect(page.getByRole("heading", { name: "Second" })).toBeVisible();
    expect(requests[1].filters).toEqual({
      genres: [],
      country: "GB",
      services: [],
    });
  });
});

test("the real save route guards its cookie", async ({ request }) => {
  const url = "http://localhost:3101/api/me";
  const empty = await request.get(url);
  expect(await empty.json()).toEqual({
    ratings: [],
    watchlist: [],
    hidden: [],
  });
  expect(empty.headers()["set-cookie"]).toBeUndefined();
  const foreign = await request.put(`${url}/watchlist/1`, {
    headers: { "Sec-Fetch-Site": "cross-site" },
  });
  expect(foreign.status()).toBe(403);
  expect((await request.put(`${url}/secrets/1`)).status()).toBe(404);
  const broken = await request.put(`${url}/watchlist/1`); // nothing behind it
  expect(broken.status()).toBe(502);
  expect(broken.headers()["set-cookie"]).toBeUndefined();
});

test("the demo keeps a watchlist in the browser", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Watchlist: The Martian" }).click();
  await page.reload();
  const list = page.getByRole("region", { name: "Your watchlist" });
  await expect(list.getByText("The Martian")).toBeVisible();
  await page.getByText("Filters", { exact: true }).click();
  await expect(page.getByLabel("Length")).toHaveCount(0);
  await expect(page.getByText("saved in this browser only")).toBeVisible();
});

test("the demo remembers films you are not interested in", async ({ page }) => {
  await page.goto("/");
  await page
    .getByRole("button", { name: "Not interested: The Martian" })
    .click();
  const film = page.getByRole("button", { name: "More like The Martian" });
  await expect(film).toHaveCount(0);
  await page.reload();
  await expect(page.getByText("not interested in (1)")).toBeVisible();
  await expect(film).toHaveCount(0);
});
