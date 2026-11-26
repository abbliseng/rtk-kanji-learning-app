<script lang="ts">
  import { glyphs } from '../lib/state.svelte';

  /** Book text: paragraphs split on blank lines; private-use glyphs drawn as images. */
  let { text }: { text: string } = $props();

  type Part = { text: string } | { glyph: string; code: string };

  /** U+E000–F8FF: the ebook's own primitive glyphs. U+F0000 and up: shapes the extractor
   * moved out of ordinary kanji code points (e.g. "horns", which the ebook types as 僞). */
  const isPrivate = (ch: string) => {
    const c = ch.codePointAt(0) ?? 0;
    return (c >= 0xe000 && c <= 0xf8ff) || (c >= 0xf0000 && c <= 0xffffd);
  };

  function parts(paragraph: string): Part[] {
    const out: Part[] = [];
    let run = '';
    for (const ch of paragraph) {
      if (!isPrivate(ch)) {
        run += ch;
        continue;
      }
      if (run) out.push({ text: run });
      run = '';
      const code = (ch.codePointAt(0) ?? 0).toString(16).padStart(4, '0');
      out.push({ glyph: glyphs.map[code] ?? '', code });
    }
    if (run) out.push({ text: run });
    return out;
  }

  const paragraphs = $derived(text.split(/\n\n+/).map(parts));
</script>

{#each paragraphs as para, i (i)}
  <p class="story">
    {#each para as part, j (j)}
      {#if 'text' in part}{part.text}{:else if part.glyph}<img class="glyph" src={part.glyph} alt="" />{:else}<span
          class="missing"
          title="Shape not available (U+{part.code})">□</span
        >{/if}
    {/each}
  </p>
{/each}

<style>
  p + p {
    margin-top: 0.7em;
  }

  .glyph {
    height: 1.25em;
    width: auto;
    vertical-align: -0.25em;
    margin: 0 0.1em;
  }

  .missing {
    color: var(--muted);
  }
</style>
