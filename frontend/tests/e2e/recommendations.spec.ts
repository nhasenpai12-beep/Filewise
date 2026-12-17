import { expect, test } from "@playwright/test";

test("demo layout fits phone, tablet and desktop", async ({
  page,
}, testInfo) => {
  for (const width of [375, 768, 1440]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/");
    await expect(
      page.getByRole("heading", { name: "Find your next movie." }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "The Martian", exact: true }),
    ).toBeVisible();
    await expect(page.locator("article")).toHaveCount(4);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBe(true);
    await page.screenshot({
      path: testInfo.outputPath(`framewise-${width}.png`),
      fullPage: true,
    });
  }
});

test("keyboard search updates results only on submission", async ({ page }) => {
  await page.goto("/");
  const search = page.getByRole("combobox", { name: "A movie you love" });
  await search.fill("Arrival");
  await expect(page.getByRole("option", { name: /Arrival/ })).toBeVisible();
  await search.press("ArrowDown");
  await search.press("Enter");
  await expect(
    page.getByRole("heading", { name: "Because you chose Interstellar" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Recommend movies" }).click();
  await expect(
    page.getByRole("heading", { name: "Because you chose Arrival" }),
  ).toBeVisible();
  await expect(
    page
      .locator("article")
      .getByRole("heading", { name: "Arrival", exact: true }),
  ).toHaveCount(0);
});

test("ratings persist, edit, exclude a film, and remove", async ({ page }) => {
  await page.goto("/");
  await page
    .getByText("Personalize with your ratings", { exact: true })
    .click();
  await page
    .getByRole("combobox", { name: "Movie to rate" })
    .fill("The Martian");
  await page.getByRole("option", { name: /The Martian/ }).click();
  await page
    .getByRole("button", { name: "New movie: 4 stars", exact: true })
    .click();
  await page.getByRole("button", { name: "Add rating" }).click();
  await expect(
    page.getByText("Ratings updated. Recommend again to refresh your picks."),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "The Martian: 3 stars", exact: true })
    .click();
  await page.reload();
  await page
    .getByText("Personalize with your ratings", { exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "The Martian: 3 stars", exact: true }),
  ).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Recommend movies" }).click();
  await expect(
    page
      .locator("article")
      .getByRole("heading", { name: "The Martian", exact: true }),
  ).toHaveCount(0);
  await page
    .getByRole("button", { name: "Remove rating for The Martian" })
    .click();
  await expect(
    page.getByRole("button", { name: "The Martian: 3 stars", exact: true }),
  ).toHaveCount(0);
});

test("loading disables duplicate requests; retry uses the failed inputs", async ({
  page,
}) => {
  await page.goto("/");
  let fail = true;
  const submitted: string[] = [];
  await page.route("**/api/recommendations", async (route) => {
    submitted.push(route.request().postDataJSON().method);
    if (fail) {
      await new Promise((resolve) => setTimeout(resolve, 500));
      await route.fulfill({ status: 502, json: { error: "Unavailable" } });
    } else await route.continue();
  });
  await page.getByRole("button", { name: "Recommend movies" }).click();
  await expect(
    page.getByRole("button", { name: "Finding movies…" }),
  ).toBeDisabled();
  await expect(page.locator("main").getByRole("alert")).toContainText(
    "Showing previous results for Interstellar",
  );
  await page
    .getByLabel("Recommendation method", { exact: true })
    .selectOption("collaborative");
  fail = false;
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page.locator("main").getByRole("alert")).toHaveCount(0);
  expect(submitted).toEqual(["hybrid", "hybrid"]);
});

test("empty, missing artwork and search failure are usable", async ({
  page,
}) => {
  await page.route("**/artwork/martian.svg", (route) => route.abort());
  await page.goto("/");
  await expect(
    page.locator("article").first().getByText("The Martian", { exact: true }),
  ).toHaveCount(2);
  await page
    .getByRole("combobox", { name: "A movie you love" })
    .fill("no-such-film");
  await expect(
    page.getByText("No movies found. Try another title."),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Recommend movies" }),
  ).toBeDisabled();
  await page.route("**/api/movies?**", (route) =>
    route.fulfill({ status: 502, json: {} }),
  );
  await page
    .getByRole("combobox", { name: "A movie you love" })
    .fill("Arrival");
  await expect(
    page.getByText("Couldn’t search movies. Type to try again."),
  ).toBeVisible();
  await page.unroute("**/api/movies?**");
  await page
    .getByRole("combobox", { name: "A movie you love" })
    .fill("Interstellar");
  await page.getByRole("option", { name: /Interstellar/ }).click();
  await page.route("**/api/recommendations", async (route) => {
    const response = await route.fetch();
    await route.fulfill({ json: { ...(await response.json()), items: [] } });
  });
  await page.getByRole("button", { name: "Recommend movies" }).click();
  await expect(
    page.getByText("No recommendations found. Try another movie or method."),
  ).toBeVisible();
});

test("more like this, rating on a card, and show more", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("article")).toHaveCount(4);
  await page.getByRole("button", { name: /^Show \d+ more$/ }).click();
  expect(await page.locator("article").count()).toBeGreaterThan(4);

  await page.getByRole("button", { name: "Rate Arrival: 5 stars" }).click();
  await expect(
    page.getByText("Your ratings changed. Refresh to see picks that use them."),
  ).toBeVisible();
  await page.getByRole("button", { name: "Refresh picks" }).click();
  await expect(
    page
      .locator("article")
      .getByRole("heading", { name: "Arrival", exact: true }),
  ).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Refresh picks" })).toHaveCount(
    0,
  );

  await page.getByRole("button", { name: "More like The Martian" }).click();
  await expect(
    page.getByRole("heading", { name: "Because you chose The Martian" }),
  ).toBeVisible();
  await expect(
    page.getByRole("combobox", { name: "A movie you love" }),
  ).toHaveValue("The Martian (2015)");
});

test("chat shows streamed answers with verified film cards", async ({
  page,
}) => {
  const events = [
    {
      type: "movies",
      movies: [
        {
          id: "164179",
          title: "Arrival",
          year: 2016,
          genres: ["Sci-fi", "Drama"],
          backdropUrl: "/artwork/arrival.svg",
        },
      ],
    },
    { type: "text", text: "Try [[movie:164179]] and " },
    { type: "text", text: "[[movie:999]]." },
    { type: "done" },
  ];
  await page.route("**/api/chat", (route) =>
    route.fulfill({
      contentType: "text/event-stream",
      body: events.map((e) => `data: ${JSON.stringify(e)}\n\n`).join(""),
    }),
  );
  await page.goto("/");
  await page.getByRole("button", { name: "Ask Framewise" }).click();
  const chat = page.getByRole("dialog", { name: "Ask Framewise" });
  await chat
    .getByRole("button", { name: "A funny heist movie for tonight" })
    .click();

  await expect(chat.getByText("Try Arrival and (unknown film).")).toBeVisible();
  const cards = chat.getByRole("list", { name: "Films in this answer" });
  await expect(cards.getByRole("listitem")).toHaveCount(1);
  await cards.getByRole("button", { name: "More like Arrival" }).click();
  await expect(chat).toHaveCount(0);
  await expect(
    page.getByRole("heading", { name: "Because you chose Arrival" }),
  ).toBeVisible();
});

test("chat explains when the service isn't connected", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Ask Framewise" }).click();
  const chat = page.getByRole("dialog", { name: "Ask Framewise" });
  await chat.getByRole("textbox", { name: "Message" }).fill("hello");
  await chat.getByRole("textbox", { name: "Message" }).press("Enter");
  await expect(
    chat
      .getByRole("log", { name: "Conversation" })
      .getByText("Chat needs the connected recommendation service."),
  ).toBeVisible();
});
