---
title: "When Abstractions Outlive Their Purpose: Unifying Resources and L10n in CMP"
date: 2026-12-13
categories:
  - dev
  - l10n
tags:
  - kmp
  - compose
  - l10n
---

## How Good Abstractions Quietly Become Technical Debt

When I started working on Raccoon for Lemmy in 2023, Compose Multiplatform was still in its early
infancy. Even on Android, there was a _huge_ gap between Google's Jetpack Compose and JetBrains'
multiplatform distribution: navigation, media, permissions, and (of course!) resources.

In those times, which already feel like the "Middle Ages", you reached for third-party libraries for
anything not yet shipped out of the box.

For navigation, the ecosystem offered Precompose, Decompose, Voyager, or Guía (I covered that
journey [here](2026-07-12-navigation-in-cmp.md){ target=_blank } and more recently
[here](2026-10-27-shared-element-tx.md){ target=_blank }).

For almost everything else (MVVM, permissions, media, geolocation, and resources)
[IceRock](https://github.com/icerockdev){ target=_blank } had its `moko-*` suite.

Resources (fonts, drawables, and strings) are needed from day one, so I went with `moko-resources`.
It worked, but wiring a dedicated module across targets in mid-2023 came with plenty of friction:
manually registering `build/generated/moko/<target>Main/src` source directories for Android and
every iOS target, and exporting `api(projects.resources)` from `:shared` just so the rest of the
graph could consume them.

That pushed me to split localization (`:core:l10n`) from the rest of the resources
(`:core:resources`) and adopt [Lyricist](https://github.com/adrielcafe/lyricist){ target=_blank }
for strings in early 2024, resolving to migrate drawables and fonts as soon as a native solution
arrived.

With Lyricist, though, I ran straight into another early-KMP pain point: KSP in multi-module
projects. Generating common code meant wiring `kspCommonMainMetadata` by hand,
exposing `build/generated/ksp/metadata/commonMain/kotlin` to `commonMain`, and forcing every
`KotlinCompile` task to depend on `kspCommonMainKotlinMetadata` (the infamous
[google/ksp#567](https://github.com/google/ksp/issues/567){ target=_blank } workaround).

In hell, I thought, the devils torturing me will be more merciful.

The turning point was CMP
[1.6.10](https://github.com/JetBrains/compose-multiplatform/releases/tag/v1.6.10){ target=_blank }
(released on May 23, 2024), which stabilized multiplatform resources and added multi-module
and plurals support.

Hooray! :tada: :tada: :tada: I could finally ditch both `moko-resources` and Lyricist in favor of
the standard Compose implementation.

Because of this sequence of "hops & jumps", however, both Raccoon apps ended up carrying a lot of
historical baggage:

- resources were split across two separate subprojects (`:core:l10n` and `:core:resources`);
- huge wrapper interfaces (`Strings`, `CoreResources`, and their implementations) exposed a
  property or method for every single string and drawable: thousands of lines of mechanical glue
  code that needed manual wiring for each new resource and triggered static-analysis warnings (class
  length, method count, cyclomatic complexity);
- DI wiring was unnecessarily tangled (in Raccoon for Lemmy even more so, since the actual
  resources and implementations still lived in `:shared`);
- there were two different ways to read resources: via `CompositionLocal`s (`LocalStrings`,
  `LocalResources`) in the UI, or via injected wrapper interfaces in background/presentation logic;
- in Raccoon for Lemmy, test fixtures (`MockStrings`, `MockResources`) also had to be updated
  every time a resource was added.

By December 2026, I finally said "enough is enough". The original limitations of Compose
Multiplatform were long gone; it was high time to delete the abstractions.

## One Module, One Public `CoreRes`

The plan was simple: merge `:core:l10n` into `:core:resources` and expose Compose Multiplatform's
generated resource class directly to the rest of the project as `CoreRes`:

```kotlin
compose.resources {
    publicResClass = true
    packageOfResClass = "com.livefast.eattrash.raccoonforfriendica.core.resources"
    nameOfResClass = "CoreRes"
}
```

Beyond raw XML strings, drawables, and fonts, `:core:resources` only keeps the small l10n
utilities that actually belong there (`L10nManager`, `Locales`, platform `replaceLang`, and layout
direction helpers). Once `org.jetbrains.compose.components:components-resources` is available to
consumer modules (via our shared Compose UI dependency bundle, plus an explicit dependency in
non-UI modules like `:domain:pullnotifications`), the old façades can disappear completely:

- **UI call sites**: `LocalStrings.current.settingsTitle` and `LocalResources.current.darkMode`
  become `stringResource(CoreRes.string.settings_title)` and
  `vectorResource(CoreRes.drawable.dark_mode)`.
- **Non-composable code** (e.g., `CheckNotificationWorker`): injected `Strings` calls like
  `strings.unreadNotificationTitle()` and `strings.unreadNotificationBody(count)` become direct
  suspend calls to `getString(CoreRes.string.unread_notification_title)` and
  `getPluralString(CoreRes.plurals.unread_notification_body, count, count)`.

## Three Subtle Gotchas

Most of the migration was mechanical find-and-replace (albeit across hundreds of files!) but a few
interesting Compose and KMP edge cases popped up along the way.

### Runtime Language Switching

Previously, changing the in-app language updated `LocalStrings`, which naturally triggered
recomposition wherever strings were read. Once screens call `stringResource(CoreRes.string.*)`
directly, that implicit reactivity is gone: `L10nManager.changeLanguage(lang)` mutates platform
locale state (`Locale.setDefault` on Android/JVM, `NSUserDefaults` `"AppleLanguages"` on iOS),
which does _not_ notify Compose that the existing tree should recompose.

Wrapping the root composable in `key(lang)` would force a refresh, but at a terrible cost: it
tears down and recreates the subtree, wiping out `remember` state, scroll positions, and screen
state.

The fix was a private static `CompositionLocal` provided right alongside `LocalLayoutDirection`
(e.g. in `ProvideAppCompositionLocals` or `App.kt` in Lemmy):

```kotlin
private val LocalAppLang = staticCompositionLocalOf<String?> { null }
```

Unlike `compositionLocalOf`, changing a `staticCompositionLocalOf` invalidates the entire provided
content lambda in place, even composables that never read `LocalAppLang.current`, so every
`stringResource()` re-evaluates against the updated locale without resetting `ViewModel`s or
remembered state.

One subtle ordering bug also surfaced in `RootViewModel`:
`l10nManager.changeLanguage(settings.lang)` **must** run _before_
`updateState { it.copy(currentSettings = settings) }`. Updating state first causes Compose to
recompose on the new `lang` before `Locale.setDefault()` has actually taken effect, leaving stale
strings on screen.

### Untangling Responsibilities from `CoreResources`

Deleting a catch-all façade also exposes unrelated responsibilities that quietly accumulated over
time:

- **Fonts**: `Fonts.kt` in `:core:appearance` now builds each `FontFamily` directly from
  `Font(CoreRes.font.*)` instead of reading pre-built families from `LocalResources.current`.
- **Media player configs**: `AudioPlayerConfig` and `VideoPlayerConfig` moved back into
  `AudioPlayer.kt` and `VideoPlayer.kt`, letting `:core:resources` drop an awkward dependency on
  the media player library.

### External Translation Pipelines

Moving `composeResources/values*/strings.xml` into `:core:resources` is as easy as a `git mv`
locally, but external translation platforms like Hosted Weblate track exact file paths.

I had to remember to lock translations before merging and update the component's file mask
immediately after merging so community translations don't break.

## The Payoff Across Two Sibling Codebases

Validating the migration on Raccoon for Mastodon / Friendica first made replicating it on Raccoon
for Lemmy straightforward.

Here is what the cleanup looked like by the numbers:

| App                       | Files changed | Lines added / removed |      Delta | Major deletions                                                                                                                                                     |
|---------------------------|--------------:|----------------------:|-----------:|---------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| **Raccoon for Friendica** |           256 |       +3,199 / -4,757 | **-1,558** | `Strings` (509 LOC), `DefaultStrings` (1,500 LOC), `CoreResources` (158 LOC), `DefaultCoreResources` (590 LOC), `LocalStrings`/`LocalResources`, 3 Detekt baselines |
| **Raccoon for Lemmy**     |           402 |       +3,653 / -6,415 | **-2,762** | `SharedStrings` (1,578 LOC), `Strings` (530 LOC), `MockStrings` (1,059 LOC), `SharedResources` (585 LOC), `CoreResources` (156 LOC), `MockResources` (290 LOC)      |

Beyond deleting over 4,300 net lines of boilerplate across both repositories, tests and Compose
Previews became noticeably cleaner: no more wrapping every test in
`CompositionLocalProvider(LocalStrings provides ..., LocalResources provides ...)`, no more
maintaining `MockStrings`/`MockResources`, and no more `compose:compositionlocal-allowlist` ktlint
suppressions or `:core:l10n` Detekt baselines.

## Takeaways

What is the take-home message after such a journey? First of all, that abstractions have an
expiration date. What saved me in 2023 became pure friction in 2026: no more advantages, only
maintenance burden.

So, as a mental exercise, periodically asking oneself "does the constraint that justified this still
exist?" pays off.

Another consideration is that having two "sibling" codebases has advantages too: I can validate
the refactor in one of the projects (the more fast-paced one is the Mastodon client) and replicate
it quickly and predictably in the other.

!!! question

    What about your projects? Do you still carry around custom resource / l10n wrappers from the
    "Middle Ages"? Did you run into issues managing in-app language switching with CMP?

*[CMP]: Compose Multiplatform
*[KMP]: Kotlin Multiplatform
*[KSP]: Kotlin Symbol Processing
*[l10n]: Localization
*[UI]: User Interface
*[XML]: eXtensible Markup Language
*[MVVM]: Model-View-ViewModel
*[LOC]: Lines of Code