---
title: "Keep your code Spotless and Detekt code smells with static analysis"
date: 2026-12-08
categories:
  - dev
  - libs
tags:
  - kmp
  - compose
  - quality
---

## Why Static Analysis Matters…

First things first, definitions. For the purpose of this article, "static analysis" is an umbrella
term for all checks that are run against a project's code in its various forms (source, bytecode
or binaries) at "cold" (i.e. without executing it) in order to verify that a series of style,
quality or security requirements are met.

The purpose of these checks is to:

- enforce conventions and standards consistently across all the codebase
- catch logic flaws or bugs as early as possible, before hitting production
- find potential security vulnerabilities
- speed up code review and prevent non-compliant code from being merged.

## …More Than Ever with a Small User Base

If a commercial app has thousands of users, issues are reported within minutes after release,
either manually by users or by using crash-reporting libraries (e.g. Sentry or Firebase).

But Raccoon is a small project, maintained mostly by a solo developer, with just a few users and
crash reporting disabled by default for privacy (to avoid incurring the infamous "Tracking" F-Droid
anti-feature).

Before pushing new features to prod I make both automated unit tests and manual tests; before
releases I run some "smoke tests" to ensure that the app is functional, but this is not
always enough to guarantee it is bug-free.

Moreover, believe it or not, the app is not small: the project is made up of 57 modules, many of
which have more than just the common source set, as there are platform-specific (Android, JVM, iOS)
sources too. Relying on self-discipline, memory and manual review as the project grows and
evolves over time (2+ years at the time of writing) simply does not scale for a solo maintainer.

Then, there are external contributions, coming from humans and AI agents (because these days you
never know who's really behind a PR). Having a set of guardrails to ensure **readability**,
**maintainability** and **compliance** with industry-standard best practices is even more important
to keep the project healthy.

In Raccoon, these goals are reached with a combination of several tools at different levels:

- **Layer 0**: compiler guardrails;
- **Layer 1**: linting;
- **Layer 2**: code smell analysis.

In this article we'll examine them one by one, seeing how they were integrated in the workflow and
what kind of issues they help solve.

## Layer 0: Compiler Guardrails

All code has to go through the compiler during builds, right? So why not leverage the **compiler**
itself for some of the checks?

The Kotlin compiler offers, indeed, some useful flags such as:

- `-Xreturn-value-checker` to catch unused return values, which are usually a code smell;
- `-Xname-based-destructuring` to avoid bugs due to error-prone positional destructuring.

In a multi-module project like Raccoon, the best way to consistently adopt these compiler flags
across the whole project is to use a convention plugin, like I did in `KotlinMultiplatformPlugin`.

By enabling them, I had two immediate payoffs:

- there were misuses of `onEach` where `forEach` was intended;
- `runCatching` had been used too liberally, at the risk of swallowing `CancellationException`s in
  some cases.

## Layer 1: Linters & Formatters

Here, the tools used are [Spotless](https://github.com/diffplug/spotless){ target=_blank } in
combination with [Ktlint](https://github.com/ktlint/ktlint){ target=_blank }.

The latter can be considered as the "brain" with its rulesets for format and style of Kotlin code
(complemented with [Compose rules](https://github.com/mrmans0n/compose-rules/){ target=_blank }).

The former is the "arm" as it provides useful Gradle tasks to check that the rules are met and to
apply fixes automatically and deterministically.

The configuration, again, is done with a convention plugin (`SpotlessPlugin`) applied to all
subprojects. The formatting check has been built into the CI build pipeline with a fail-fast
approach so that:

- if the formatting check fails, more expensive build tasks are skipped;
- a failure in the linter is considered a blocking check so that non-compliant PRs are not merged
  (and if `master` is accidentally broken, no releases can be done).

When I introduced Spotless + Ktlint, several sources were changed to ensure a consistent style but,
since then, the readability improvements have been tangible over time.

## Layer 2: Code Smell Analysis

For quite a long time, I thought using a linter was enough considering this is a personal side
project. But as months passed and I found myself having to maintain (and evolve!) the project, I
realized I was wrong.

Spotless ensures code *looks* consistent, but won't raise an eyebrow if it finds a 500-line
Composable, a 25-branch `when` or `if` block, a function with 14 parameters and 10 exit points,
a bunch of magic numbers and literal strings, or exception catch-all clauses.

To ensure that the code is maintainable, that no anti-patterns, performance bottlenecks or security
issues are accidentally introduced, a more powerful static analyzer is needed.

The choice I made was [Detekt](https://detekt.dev/){ target=_blank }, which was integrated with
a dedicated convention plugin (`DetektPlugin`) applied to all subprojects to centralize rules and
configuration. As with Spotless, checks were integrated in the CI workflows in a fail-fast fashion,
so that feedback arrives as early as possible and more expensive tasks are delayed.

But I did so after 2+ years of work on the project, and there were already a lot of violations.
Since fixing everything in a single "big bang" PR is utterly risky (and unrealistic), I opted for
creating baselines and silencing some violations, iterating little by little over time
to reduce the exceptions. By doing so, all *new code* is expected to have zero violations from day
one, while legacy debt is paid down module by module as I have time.

What did I find using Detekt? The top violations were:

- `ComplexCondition` (especially in the UI layer for lazy list management);
- `CyclomaticComplexMethod` (usually for multi-branch conditional expressions);
- `LongMethod` / `LargeClass` (yes, I agree, but life is not easy);
- `LongParameterList` (in the network layer where service methods mimic remote endpoints with many
  params);
- `MagicNumber` (especially in Composables for weights, aspect ratios, etc.);
- `ReturnCount` (sometimes I was too lenient with myself on style);
- `UnusedParameter` / `UnusedImport` (due to partial migrations over time);
- `InjectDispatcher` (is this really needed with modern Kotlin test libraries?).

By fixing those violations, though, I discovered real bugs, e.g. font size deserialization had an
incorrect mapping and HTML formatting was incorrectly adding multiple newlines.

Some fine-tuning was also needed to avoid false-positives, e.g.

- `LongParameterList` clashes with constructor-injection and the Compose state-hoisting pattern;
- `MagicNumber` can be ignored for `@Preview` functions;
- `UnusedImport` is raised in cases where it shouldn't, e.g. for `kotlinx.coroutines.IO` in KMP
  (see [9269](https://github.com/detekt/detekt/issues/9269){ target=_blank }).

## Takeaways

Here is what I realized during this journey:

- static analysis should be treated as a layered system where multiple tools contribute to a common
  goal, each with its own strengths;
- it is important to fine-tune tools to a "tailor-made" configuration which takes into consideration
  the project stack (Compose, Metro, AGP, KMP) so that warnings are real signals, not just "noise";
- checks work better when wired both in convention plugins (to adopt them everywhere consistently)
  and in CI, so that feedback is fast and no breaking changes are accidentally merged;
- expectations, verification commands and anti-cheat rules should be documented so that both human
  contributors and AI agents play by the same standards;
- small-paced improvements are better than "big bang" refactorings: when adopting stricter
  standards, you can have zero tolerance for new deltas and keep improving legacy code little by
  little.

!!! question

    What about your projects? Did static analysis catch any sneaky bugs in your projects too?
    Do you find it useful or do you think that it increases the amount of work instead of
    reducing it, especially for contributions on a volunteer basis?

*[AGP]: Android Gradle Plugin
*[CI]: Continuous Integration
*[JVM]: Java Virtual Machine
*[KMP]: Kotlin Multiplatform
*[PR]: Pull Request
*[UI]: User Interface
