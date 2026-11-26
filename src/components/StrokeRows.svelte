<script lang="ts">
  /** The book's stroke-by-stroke figures for a kanji or primitive. */
  let { rows, label = 'Stroke order' }: { rows: string[]; label?: string } = $props();
</script>

{#if rows.length}
  <figure>
    {#each rows as src, i (i)}
      <img {src} alt="{label}, step by step" />
    {/each}
  </figure>
{/if}

<style>
  figure {
    margin: 0;
    display: grid;
    justify-items: center;
    gap: 6px;
    padding: 10px 0 4px;
  }

  img {
    max-width: 100%;
    height: auto;
    max-height: 48px;
  }
</style>
