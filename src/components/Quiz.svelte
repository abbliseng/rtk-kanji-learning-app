<script lang="ts">
  import { tick } from 'svelte';
  import { db } from '../lib/db';
  import { byFrame, TOTAL } from '../lib/kanji';
  import { pickLookalikes, shuffle } from '../lib/session';
  import { stageName } from '../lib/srs';
  import { app, logAnswer, store } from '../lib/state.svelte';
  import StoryPanel from './StoryPanel.svelte';

  let {
    frames,
    title,
    kind,
    choicesOf,
    onitemdone,
    onfinish,
    onquit,
    extraStarted = []
  }: {
    frames: number[];
    title: string;
    kind: 'lesson' | 'review';
    /** How many kanji to choose from for this frame (the answer included). */
    choicesOf: (frame: number) => number;
    /** Called once per kanji when it is finally answered right; may return its new stage. */
    onitemdone: (frame: number, wrongInSession: boolean) => Promise<number | void>;
    onfinish: () => void;
    onquit: () => void;
    extraStarted?: number[];
  } = $props();

  // svelte-ignore state_referenced_locally
  let queue = $state(shuffle(frames));
  // svelte-ignore state_referenced_locally
  const total = frames.length;
  let finished = $state(0);
  const wrongCount = new Map<number, number>();

  type Feedback = {
    frame: number;
    correct: boolean;
    /** The kanji picked when it was the wrong one. */
    picked?: number;
    newStage?: number;
    logId: number;
  };
  let feedback = $state<Feedback | null>(null);
  let continueBtn = $state<HTMLButtonElement>();
  let busy = false;

  const current = $derived(queue[0]);
  const options = $derived.by(() => {
    if (current === undefined) return [];
    const started = new Set([...store.progress.keys(), ...extraStarted]);
    const wrong = pickLookalikes(current, (f) => byFrame(f).parts, started, TOTAL, choicesOf(current) - 1);
    return shuffle([current, ...wrong]);
  });
  const columns = $derived(options.length <= 4 ? 2 : options.length <= 9 ? 3 : 4);

  $effect(() => {
    if (feedback) tick().then(() => continueBtn?.focus());
  });

  async function choose(picked: number) {
    if (busy || current === undefined) return;
    busy = true;
    const frame = current;
    const correct = picked === frame;
    const stageBefore = store.progress.get(frame)?.stage ?? 0;
    const logId = await logAnswer({
      frame,
      at: Date.now(),
      mode: kind === 'lesson' ? 'lesson' : 'choice',
      correct,
      picked: correct ? undefined : picked,
      choices: options.length,
      stageBefore,
      stageAfter: stageBefore
    });
    const rest = queue.slice(1);
    let newStage: number | undefined;
    if (correct) {
      queue = rest;
      finished++;
      newStage = (await onitemdone(frame, (wrongCount.get(frame) ?? 0) > 0)) ?? undefined;
      if (newStage !== undefined) await db.reviewLog.update(logId, { stageAfter: newStage });
    } else {
      wrongCount.set(frame, (wrongCount.get(frame) ?? 0) + 1);
      const at = Math.min(rest.length, 3 + Math.floor(Math.random() * 3));
      queue = [...rest.slice(0, at), frame, ...rest.slice(at)];
    }
    feedback = { frame, correct, picked: correct ? undefined : picked, newStage, logId };
    busy = false;
  }

  /** "I knew that": undo a mis-tap. */
  async function override() {
    if (!feedback || feedback.correct || busy) return;
    busy = true;
    const frame = feedback.frame;
    const idx = queue.indexOf(frame);
    if (idx >= 0) queue = [...queue.slice(0, idx), ...queue.slice(idx + 1)];
    wrongCount.set(frame, (wrongCount.get(frame) ?? 1) - 1);
    finished++;
    const newStage = (await onitemdone(frame, (wrongCount.get(frame) ?? 0) > 0)) ?? undefined;
    await db.reviewLog.update(feedback.logId, { correct: true, overridden: true, stageAfter: newStage });
    feedback = { ...feedback, correct: true, newStage };
    busy = false;
  }

  function next() {
    feedback = null;
    if (queue.length === 0) onfinish();
  }
</script>

<div class="quiz">
  <header>
    <button class="btn btn-quiet" onclick={onquit} aria-label="Quit">✕</button>
    <div class="progress"><div style="width: {(finished / total) * 100}%"></div></div>
    <span class="muted small">{finished}/{total} · {title}</span>
  </header>

  {#if feedback}
    {@const k = byFrame(feedback.frame)}
    <div class="result card" class:good={feedback.correct} class:bad={!feedback.correct}>
      <p class="verdict">{feedback.correct ? 'Correct' : 'Not this one'}</p>
      <span class="kanji answer">{k.kanji}</span>
      <h2>{k.keyword}</h2>
      <p class="muted small">
        Frame {k.frame}{#if feedback.newStage !== undefined}
          · now {stageName(feedback.newStage)}{/if}
      </p>
      {#if feedback.picked !== undefined && !feedback.correct}
        {@const p = byFrame(feedback.picked)}
        <button class="picked" onclick={() => (app.detail = p.frame)}>
          You picked <span class="kanji">{p.kanji}</span> <strong>{p.keyword}</strong>
          <span class="muted small">· compare the two stories ›</span>
        </button>
      {/if}
    </div>

    <div class="buttons">
      <button class="btn btn-primary btn-block" bind:this={continueBtn} onclick={next}>Continue</button>
      {#if !feedback.correct && kind === 'review'}
        <button class="btn btn-quiet" onclick={override}>I knew that (mis-tap)</button>
      {/if}
    </div>

    <div class="card"><StoryPanel frame={feedback.frame} compact /></div>
  {:else if current !== undefined}
    <div class="prompt">
      <h1>{byFrame(current).keyword}</h1>
      <p class="muted small">Recall the story, write the kanji on paper or your palm, then pick it.</p>
    </div>
    <div class="choices" style="grid-template-columns: repeat({columns}, 1fr)">
      {#each options as f (f)}
        <button class="choice kanji" onclick={() => choose(f)} aria-label="Option {byFrame(f).kanji}">{byFrame(f).kanji}</button>
      {/each}
    </div>
  {/if}
</div>

<style>
  .quiz {
    max-width: 640px;
    margin: 0 auto;
    min-height: 100dvh;
    padding: calc(8px + env(safe-area-inset-top)) 16px calc(24px + env(safe-area-inset-bottom));
    display: flex;
    flex-direction: column;
    gap: 16px;
  }

  header {
    display: flex;
    align-items: center;
    gap: 10px;
  }

  header .btn {
    padding: 8px;
  }

  .progress {
    flex: 1;
    height: 6px;
    border-radius: 3px;
    background: var(--surface-2);
    overflow: hidden;
  }

  .progress div {
    height: 100%;
    background: var(--accent);
    transition: width 0.2s;
  }

  .prompt {
    display: grid;
    justify-items: center;
    gap: 10px;
    padding: 32px 0 12px;
    text-align: center;
  }

  .prompt h1 {
    font-size: 2.2rem;
  }

  .choices {
    display: grid;
    gap: 10px;
  }

  .choice {
    aspect-ratio: 1;
    border: 1px solid var(--border);
    background: var(--surface);
    border-radius: var(--radius);
    font-size: clamp(2rem, 11vw, 3.4rem);
    font-family: var(--kanji-sans);
    color: var(--text);
    cursor: pointer;
  }

  .choice:active {
    background: var(--surface-2);
  }

  .result {
    text-align: center;
    display: grid;
    justify-items: center;
    gap: 6px;
  }

  .result.good {
    border-color: var(--good);
  }

  .result.bad {
    border-color: var(--bad);
  }

  .verdict {
    font-weight: 700;
    color: var(--good);
  }

  .bad .verdict {
    color: var(--bad);
  }

  .answer {
    font-size: 5.5rem;
    font-family: var(--kanji-sans); /* same style as the choice buttons */
  }

  h2 {
    font-size: 1.5rem;
  }

  .picked {
    margin-top: 6px;
    background: var(--surface-2);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 8px 12px;
    cursor: pointer;
  }

  .picked .kanji {
    font-size: 1.4rem;
    vertical-align: middle;
  }

  .buttons {
    display: grid;
    gap: 6px;
  }
</style>
