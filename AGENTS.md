# AGENTS.md

This file provides guidance for AI agents working in the **Procyon Project** website & blog repository (`https://livefasteattrashraccoon.github.io/`).

## Repository Overview

This repository is **twofold**, combining a static documentation/blog site and a standalone Kotlin CLI tool in the same repository:

1. **Static Site & Blog (`docs/`, `zensical.toml`, `overrides/`)**: Markdown content built into a static site with **Zensical**, using the built-in **blog plugin** for posts located in `docs/blog/posts/` and deployed to GitHub Pages.
2. **RSS Feed Generator (`rss-generator/`)**: A standalone, multi-module **Kotlin/JVM (Gradle)** executable program that reads blog post metadata from `rss-generator/core/data/src/main/resources/metadata.yml` and generates the RSS 2.0 XML feed at `docs/blog/rss.xml`.

```text
.
├── zensical.toml                # Zensical site, theme, navigation, and plugin configuration
├── overrides/
│   └── main.html                # Theme override injecting the RSS <link rel="alternate"> tag
├── docs/                        # Static site Markdown sources and assets
│   ├── index.md, about.md, ...  # Top-level pages
│   ├── assets/                  # Site logo and images
│   └── blog/
│       ├── index.md             # Blog landing page
│       ├── posts/               # Blog post Markdown files (YYYY-MM-DD-*.md)
│       └── rss.xml              # GENERATED RSS 2.0 feed (do not hand-edit)
├── drafts/
│   └── ideation.md              # Editorial plan (not published; keep in sync with new posts)
├── site/                        # Zensical build output (git-ignored)
├── rss-generator/               # Standalone Kotlin/JVM Gradle project
│   ├── app/                     # CLI entry point (MainKt) and Metro root graph
│   ├── core/
│   │   ├── model/               # PostData domain model
│   │   ├── utils/               # Date parsing/formatting (Europe/Rome)
│   │   └── data/                # YAML loader reading src/main/resources/metadata.yml
│   ├── domain/                  # RSS XML generation & FilePrinter -> docs/blog/rss.xml
│   └── build-logic/             # Gradle convention plugins (JVM, DI, Test, Spotless)
└── .github/workflows/
    ├── docs.yml                 # Builds Zensical site and deploys to GitHub Pages
    └── build.yml                # Runs ./gradlew build on rss-generator
```

---

## Part 1: Static Site & Blog (Zensical)

### Structure & Configuration

- **Config**: `zensical.toml` configures navigation (`nav`), theme (`slate` / `default` palettes, fonts, feature toggles), Markdown extensions (admonitions, code copy/annotations, footnotes, tabs, Mermaid diagrams, Arithmatex, Twemoji), and plugins:
  - `[project.plugins.blog]` with `post_dir = "blog/posts"`, `archive = true`, `categories = true`, `post_readtime = true`.
  - `[project.plugins.tags]` for tag indexing.
- **Template overrides**: `overrides/main.html` extends `base.html` to advertise `https://livefasteattrashraccoon.github.io/blog/rss.xml`.
- **Blog posts**: Live in `docs/blog/posts/` using the naming convention `YYYY-MM-DD-<short-slug>.md` and YAML frontmatter:
  ```yaml
  ---
  title: "Post Title"
  date: 2026-11-22
  categories:
    - dev
  tags:
    - kmp
  ---
  ```
- **Editorial plan (`drafts/ideation.md`)**: Tracks planned and published blog articles organized by theme (with suggested categories/tags) and engagement guidelines. It is not published to the site, but **must be kept in sync** whenever a new article is created (check off a planned topic or add a new `- [x] <Title> (DD/MM/YYYY)` entry under the matching section).
- **Generated output**: `site/` is git-ignored and produced by Zensical. Never commit `site/`.
- **`docs/blog/rss.xml`**: Treated as a generated artifact produced by `rss-generator`. Update `metadata.yml` and re-run the generator instead of editing `rss.xml` manually.

### Commands (run from repository root)

```bash
# Install Zensical (CI uses 0.0.65)
pip install zensical==0.0.65

# Local development server
zensical serve

# Production static build (outputs to site/)
zensical build --clean
```

---

## Part 2: RSS Generator (`rss-generator/`)

### Tech Stack & Architecture

- **Toolchain**: JDK 21 (Temurin), Gradle `9.6.0`, Kotlin `2.3.21` (see `rss-generator/gradle/libs.versions.toml`).
- **DI**: Metro (`dev.zacsweers.metro`) via `@SingleIn(AppScope::class)` and `@ContributesBinding(AppScope::class)`.
- **Libraries**: `yamlkt` + `kotlinx.serialization` (YAML parsing), `kotlin-xml-builder` (RSS 2.0 XML construction), Kotlin Coroutines.
- **Testing**: JUnit Platform (`junit-jupiter-engine`), `kotlin-test`, `kotlinx-coroutines-test`, MockK.
- **Formatting**: Spotless + `ktlint` (`1.6.0`), applied to both `.kt` and `.gradle.kts` files via `com.livefast.eattrash.spotless`.
- **Convention plugins** (`rss-generator/build-logic/conventions`):
  - `com.livefast.eattrash.jvm`
  - `com.livefast.eattrash.di`
  - `com.livefast.eattrash.test`
  - `com.livefast.eattrash.spotless`

### Data Flow

1. `PostRepositoryImpl` (`:core:data`) reads the classpath resource `/metadata.yml` (`rss-generator/core/data/src/main/resources/metadata.yml`) and converts entries into `PostData` models using `DateUtils` (`Europe/Rome` timezone).
2. `RssGeneratorImpl` (`:domain`) builds the RSS 2.0 XML document (channel metadata + `<item>` entries). The **first entry's date** is used as the channel's `<lastBuildDate>`, so entries in `metadata.yml` must be kept in **reverse chronological order (newest first)**.
3. `FilePrinterImpl` (`:domain`) writes the XML string (UTF-8) to the relative path `docs/blog/rss.xml` (`FilePrinter.OUTPUT_FILE_PATH`).

### `metadata.yml` Schema

File: `rss-generator/core/data/src/main/resources/metadata.yml`

```yaml
metadata:
  - title: "Post Title"
    date: '2026-11-22 21:50:00 +0100'
    lastSegment: '2026/11/22/post-title-slug'
    summary: >
      Short summary paragraph for the RSS <description> element.
```

- `date`: Must follow `yyyy-MM-dd HH:mm:ss ZZZ` (e.g. `+0100` for CET or `+0200` for CEST).
- `lastSegment`: Path appended to `https://livefasteattrashraccoon.github.io/blog/` for `<link>` and `<guid>`. It must match the permalink generated by the Zensical blog plugin (`YYYY/MM/DD/<slugified-title>`).

### Building, Testing, and Running

> **Working Directory Requirement:** `FilePrinter` writes to the relative path `docs/blog/rss.xml`. The executable **must** be invoked with the **repository root** as the current working directory. Note that running `./gradlew :app:run` directly inside `rss-generator/` executes from `rss-generator/app/` and will write to `rss-generator/app/docs/blog/rss.xml` instead of the repository's `docs/blog/rss.xml`.

```bash
# Build, run unit tests, and verify Spotless/ktlint formatting
cd rss-generator && ./gradlew build

# Run tests only
cd rss-generator && ./gradlew test

# Check or auto-fix Kotlin / Gradle formatting
cd rss-generator && ./gradlew spotlessCheck
cd rss-generator && ./gradlew spotlessApply

# Regenerate docs/blog/rss.xml (run from the REPOSITORY ROOT)
./rss-generator/gradlew -p rss-generator :app:installDist
./rss-generator/app/build/install/app/bin/app
```

When running `MainKt` from IntelliJ IDEA / Android Studio, ensure the run configuration's working directory is set to the repository root.

---

## Common Workflows

### Adding or Updating a Blog Post

1. Create or edit the Markdown file in `docs/blog/posts/YYYY-MM-DD-<short-slug>.md` with `title`, `date`, `categories`, and `tags` frontmatter.
2. Update `drafts/ideation.md` to keep the editorial plan in sync (mark the corresponding planned topic as `- [x]` with its publication date `(DD/MM/YYYY)`, or add a new checked entry under the appropriate section).
3. Add or update the corresponding entry at the **top** of `rss-generator/core/data/src/main/resources/metadata.yml`, making sure `lastSegment` matches the Zensical post URL (`YYYY/MM/DD/<slugified-title>`).
4. Regenerate `docs/blog/rss.xml` from the repository root:
   ```bash
   ./rss-generator/gradlew -p rss-generator :app:installDist
   ./rss-generator/app/build/install/app/bin/app
   ```
5. Verify:
   - Check the diff in `docs/blog/rss.xml`.
   - Run `zensical build --clean` (if Zensical is installed) to verify links, frontmatter, and generated post URLs match `lastSegment`.
   - Run `cd rss-generator && ./gradlew build` if any code under `rss-generator/` was changed.

### Modifying `rss-generator` Code

- Follow existing module boundaries (`:app` -> `:domain`, `:core:data`, `:core:utils`, `:core:model`) and Metro DI patterns (`@ContributesBinding(AppScope::class)` + `@Inject`).
- Add or update unit tests in the corresponding module (`src/test/kotlin`).
- Run `cd rss-generator && ./gradlew spotlessApply build` before finishing so CI passes (`build.yml` executes `cd rss-generator && ./gradlew build`).

---

## CI/CD Workflows

- **`.github/workflows/docs.yml`**: Triggers on pushes to `main`. Installs `zensical==0.0.65`, runs `zensical build --clean`, and deploys `site/` to GitHub Pages.
- **`.github/workflows/build.yml`**: Triggers on pushes and pull requests to `main`. Runs `cd rss-generator && ./gradlew build` with Temurin JDK 21 and Gradle `9.6.0`.
