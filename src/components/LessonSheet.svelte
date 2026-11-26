<script lang="ts">
  import type { BookNote } from '../lib/db';
  import { byFrame, LESSONS } from '../lib/kanji';
  import { app, lessonIntro, lessonNotes } from '../lib/state.svelte';
  import BookText from './BookText.svelte';

  /** A lesson's introduction and Heisig's notes between its frames. */
  let { lesson, onclose }: { lesson: number; onclose: () => void } = $props();

  const frames = $derived(LESSONS.find((l) => l.lesson === lesson)?.frames ?? []);
  let intro = $state<string | undefined>();
  let notes = $state<BookNote[]>([]);
  let loaded = $state(false);

  $effect(() => {
    const n = lesson;
    void app.bookCount;
    loaded = false;
    Promise.all([lessonIntro(n), lessonNotes(n)]).then(([i, ns]) => {
      intro = i;
      notes = ns;
      loaded = true;
    });
  });
</script>

<div class="backdrop" onclick={onclose} role="presentation"></div>
<div class="sheet" role="dialog" aria-modal="true" aria-label="Lesson {lesson}">
  <button class="close btn btn-quiet" onclick={onclose} aria-label="Close">✕</button>
  <header>
    <h2>Lesson {lesson}</h2>
    {#if frames.length}
      <p class="muted small">
        Frames {frames[0].frame}–{frames.at(-1)?.frame} · {frames.length} kanji
      </p>
    {/if}
  </header>

  {#if !loaded}
    <p class="muted small">Loading…</p>
  {:else if app.bookCount === 0}
    <p class="muted small">Import your book data in Settings to read the lesson introductions here.</p>
  {:else}
    {#if intro}
      <BookText text={intro} />
    {:else}
      <p class="muted small">This lesson has no introduction in the book.</p>
    {/if}
    {#each notes as n, i (i)}
      <section class="note">
        <p class="muted small">
          Note after frame {n.afterFrame} <span class="kanji">{byFrame(n.afterFrame).kanji}</span>
          {byFrame(n.afterFrame).keyword}
        </p>
        <BookText text={n.text} />
      </section>
    {/each}
  {/if}
</div>

<style>
  .backdrop {
    position: fixed;
    inset: 0;
    z-index: 40;
    background: rgb(0 0 0 / 0.5);
  }

  .sheet {
    position: fixed;
    z-index: 41;
    inset: auto 0 0 0;
    max-height: 88dvh;
    overflow-y: auto;
    max-width: 640px;
    margin: 0 auto;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius-lg) var(--radius-lg) 0 0;
    padding: 20px 18px calc(24px + env(safe-area-inset-bottom));
    display: grid;
    gap: 14px;
  }

  .close {
    position: absolute;
    top: 8px;
    right: 8px;
  }

  h2 {
    font-size: 1.4rem;
  }

  .note {
    border-left: 2px solid var(--border);
    padding-left: 10px;
    display: grid;
    gap: 6px;
  }
</style>
