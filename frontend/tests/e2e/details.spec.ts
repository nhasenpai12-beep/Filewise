import { expect, test, type Page } from "@playwright/test";

const film = (id: string, title: string) => ({
  id,
  title,
  year: 2016,
  genres: ["Drama"],
  posterUrl: "/artwork/arrival.svg",
});
const FILMS = [film("1", "First"), film("2", "Second"), film("3", "Third")];

test.describe("connected service", () => {
  test.use({ baseURL: "http://localhost:3101", locale: "en-GB" });

  async function open(page: Page) {
    const asked: string[] = [];
    await page.route("**/api/me", (route) =>
      route.fulfill({ json: { ratings: [], watchlist: [], hidden: [] } }),
    );
    await page.route("**/api/movies?**", (route) =>
      route.fulfill({ json: { items: FILMS } }),
    );
    await page.route("**/api/recommendations", (route) => {
      const { seedMovieIds, method } = route.request().postDataJSON();
      return route.fulfill({
        json: {
          seedMovies: FILMS.filter((movie) => seedMovieIds.includes(movie.id)),
          requestedMethod: method,
          appliedMethod: method,
          isDemo: false,
          items: FILMS.filter((movie) => !seedMovieIds.includes(movie.id)).map(
            (movie, index) => ({ movie, rank: index + 1, reasons: ["Drama"] }),
          ),
        },
      });
    });
    await page.route(/\/api\/movies\/\d+\?/, (route) => {
      const url = new URL(route.request().url());
      const id = url.pathname.split("/").pop()!;
      const country = url.searchParams.get("country")!;
      asked.push(`${id}-${country}`);
      const services = { GB: "Brit Player", US: "Yank Flix" }[country];
      return route.fulfill({
        json: {
          movie: FILMS.find((movie) => movie.id === id),
          overview: `About film ${id}.`,
          runtime: 148,
          trailerKey: id === "3" ? "abcdefghijk" : undefined,
          directors: ["Dee Rector"],
          cast: [{ name: "Ann Actor", character: "Hero" }],
          average: 4.1,
          ratingCount: 1200,
          similar: FILMS.filter((movie) => movie.id !== id),
          country,
          countries: ["FR", "GB", "US"],
          watchStatus: services ? "available" : "none",
          watch: services && {
            link: "https://www.themoviedb.org/movie/1/watch",
            stream: [{ name: services }],
            free: [],
            rent: [],
            buy: [],
          },
        },
      });
    });
    await page.goto("/");
    const search = page.getByRole("combobox", { name: "A movie you love" });
    await search.fill("First");
    await page.getByRole("option", { name: /First/ }).click();
    await page.getByRole("button", { name: "Recommend movies" }).click();
    await expect(
      page.getByRole("heading", { name: "Because you chose First" }),
    ).toBeVisible();
    return asked;
  }

  test("a poster opens everything, and Escape returns to it", async ({
    page,
  }) => {
    await open(page);
    const poster = page.getByRole("button", { name: "Details for Third" });
    await poster.click();
    const dialog = page.getByRole("dialog", { name: "Third" });
    await expect(dialog.getByText("About film 3.")).toBeVisible();
    await expect(dialog.getByText("2h 28m")).toBeVisible();
    await expect(dialog.getByText("Dee Rector")).toBeVisible();
    await expect(dialog.getByText("Ann Actor")).toBeVisible();
    await expect(dialog.getByText("Brit Player")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);
    await expect(poster).toBeFocused();
  });

  test("the top pick opens from its button and its picture", async ({
    page,
  }) => {
    await open(page);
    const dialog = page.getByRole("dialog", { name: "Second" });
    await page.getByRole("button", { name: "Details for Second" }).click();
    await dialog.getByRole("button", { name: "Close details" }).click();
    await expect(dialog).toHaveCount(0);
    await page
      .locator("article")
      .first()
      .click({ position: { x: 600, y: 40 } });
    await expect(dialog).toBeVisible();
  });

  test("the chosen country is remembered", async ({ page }) => {
    const asked = await open(page);
    await page.getByRole("button", { name: "Details for Third" }).click();
    const dialog = page.getByRole("dialog", { name: "Third" });
    const country = dialog.getByRole("combobox", { name: "Country" });
    await expect(country).toHaveValue("GB");
    await country.selectOption({ label: "United States" });
    await expect(dialog.getByText("Yank Flix")).toBeVisible();
    await expect(dialog.getByText("Brit Player")).toHaveCount(0);
    await country.selectOption({ label: "France" });
    await expect(
      dialog.getByText(
        "No services listed in France. It’s listed in 2 other countries.",
      ),
    ).toBeVisible();
    expect(asked.slice(-3)).toEqual(["3-GB", "3-US", "3-FR"]);

    await open(page);
    await page.getByRole("button", { name: "Details for Third" }).click();
    await expect(country).toHaveValue("FR");
  });

  test("similar films swap in, and More like this searches", async ({
    page,
  }) => {
    await open(page);
    await page.getByRole("button", { name: "Details for Third" }).click();
    await page
      .getByRole("dialog", { name: "Third" })
      .getByRole("button", { name: "Details for Second" })
      .click();
    const dialog = page.getByRole("dialog", { name: "Second" });
    await expect(dialog.getByText("About film 2.")).toBeVisible();
    await expect(dialog.getByText("About film 3.")).toHaveCount(0);
    await dialog.getByRole("button", { name: "More like Second" }).click();
    await expect(dialog).toHaveCount(0);
    await expect(
      page.getByRole("heading", { name: "Because you chose Second" }),
    ).toBeVisible();
  });

  test("a trailer plays on request and stops with the film", async ({
    page,
  }) => {
    const youtube: string[] = [];
    await page.route(/youtube/, (route) => {
      youtube.push(route.request().url());
      return route.fulfill({ contentType: "text/html", body: "player" });
    });
    await open(page);
    await page.getByRole("button", { name: "Details for Third" }).click();
    const dialog = page.getByRole("dialog", { name: "Third" });
    const play = dialog.getByRole("button", { name: "Watch trailer" });
    await expect(play).toBeEnabled();
    expect(youtube).toEqual([]);
    await play.click();
    const player = page.locator("iframe");
    await expect(player).toHaveAttribute("title", "Trailer for Third");
    await expect(
      dialog.getByRole("link", { name: /Open on YouTube/ }),
    ).toBeVisible();
    // Scroll first: Chromium drops a click sent in the same instant as a scroll
    // that moves an embedded player, which only a test can do.
    const stop = dialog.getByRole("button", { name: "Stop trailer" });
    await stop.scrollIntoViewIfNeeded();
    await stop.click();
    await expect(player).toHaveCount(0);

    await play.click();
    await expect(player).toHaveCount(1);
    const similar = dialog.getByRole("button", { name: "Details for Second" });
    await similar.scrollIntoViewIfNeeded();
    await similar.click();
    const second = page.getByRole("dialog", { name: "Second" });
    await expect(second.getByText("About film 2.")).toBeVisible();
    await expect(player).toHaveCount(0);
    await expect(second.getByRole("button", { name: /trailer/ })).toHaveCount(
      0,
    );
  });

  test("a failed lookup can be retried", async ({ page }) => {
    await open(page);
    const fail = /\/api\/movies\/3\?/;
    await page.route(fail, (route) => route.fulfill({ status: 502, json: {} }));
    await page.getByRole("button", { name: "Details for Third" }).click();
    const dialog = page.getByRole("dialog", { name: "Third" });
    await expect(dialog.getByRole("alert")).toContainText("couldn’t load");
    await expect(dialog.getByRole("button", { name: /trailer/ })).toHaveCount(
      0,
    );
    await page.unroute(fail);
    await dialog.getByRole("button", { name: "Retry" }).click();
    await expect(dialog.getByText("About film 3.")).toBeVisible();
    await expect(
      dialog.getByRole("button", { name: "Watch trailer" }),
    ).toBeEnabled();
  });

  test("chat posters open above the chat", async ({ page }) => {
    await open(page);
    const events = [
      { type: "movies", movies: [FILMS[2]] },
      { type: "text", text: "Try [[movie:3]]." },
      { type: "done" },
    ];
    await page.route("**/api/chat", (route) =>
      route.fulfill({
        contentType: "text/event-stream",
        body: events.map((e) => `data: ${JSON.stringify(e)}\n\n`).join(""),
      }),
    );
    await page.getByRole("button", { name: "Ask Framewise" }).click();
    const chat = page.getByRole("dialog", { name: "Ask Framewise" });
    await chat
      .getByRole("button", { name: "A funny heist movie for tonight" })
      .click();
    const poster = chat.getByRole("button", { name: "Details for Third" });
    const dialog = page.getByRole("dialog", { name: "Third" });
    await poster.click();
    await page.keyboard.press("Escape");
    await expect(dialog).toHaveCount(0);
    await expect(chat).toBeVisible();
    await poster.click();
    await dialog.getByRole("button", { name: "More like Third" }).click();
    await expect(chat).toHaveCount(0);
    await expect(
      page.getByRole("heading", { name: "Because you chose Third" }),
    ).toBeVisible();
  });
});

test("demo mode says what's missing", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Details for The Martian" }).click();
  await expect(
    page
      .getByRole("dialog", { name: "The Martian" })
      .getByText("This is the demo catalogue.", { exact: false }),
  ).toBeVisible();
});
