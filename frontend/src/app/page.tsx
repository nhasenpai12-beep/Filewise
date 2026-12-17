import { Film } from "lucide-react";
import Link from "next/link";
import { RecommendationExperience } from "@/components/recommendation-experience";
import { demoPreview } from "@/lib/mock-data";

export const dynamic = "force-dynamic";

export default function Home() {
  const isDemo = !process.env.RECOMMENDATION_API_URL;
  return (
    <>
      <a className="skip-link" href="#main">
        Skip to movie recommendations
      </a>
      <header className="border-b border-rule">
        <div className="page-container flex h-16 items-center justify-between gap-6">
          <Link
            href="/"
            aria-label="Framewise home"
            className="flex items-center gap-2.5 text-ink"
          >
            <Film
              size={20}
              strokeWidth={1.5}
              className="text-accent"
              aria-hidden="true"
            />
            <span className="caps caps-400 text-[1.6rem]">Framewise</span>
          </Link>
          <span className="hidden text-sm text-muted sm:block">
            Good films. Less searching.
          </span>
        </div>
      </header>
      <main id="main" className="page-container pt-14 pb-24 sm:pt-20">
        <section
          aria-labelledby="page-title"
          className="mb-10 grid gap-6 lg:grid-cols-12 lg:items-end"
        >
          <h1
            id="page-title"
            className="caps caps-200 max-w-none text-display lg:col-span-8"
          >
            Find your next movie.
          </h1>
          <p className="text-lead max-w-[34ch] text-ink-2 lg:col-span-4 lg:pb-2">
            Start with a film you love. Discover what comes next.
          </p>
        </section>
        <RecommendationExperience
          initialData={isDemo ? demoPreview : null}
          isDemo={isDemo}
        />
        <footer className="mt-20 grid gap-2 border-t border-rule pt-6 text-sm text-muted sm:grid-cols-2">
          <span>A little less scrolling. A little more cinema.</span>
          <span className="sm:text-right">Made for your next movie night.</span>
          {!isDemo && (
            <span className="sm:col-span-2">
              Movie images and details from TMDB, watch listings from JustWatch.
              This product uses the TMDB API but is not endorsed or certified by
              TMDB.
            </span>
          )}
        </footer>
      </main>
    </>
  );
}
