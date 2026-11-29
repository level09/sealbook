// Ask the case a question now. The answer is sentences, each with the claims it
// rests on; a reading to check, never a finding.
export const AskCase = {
  name: 'AskCase',
  props: {investigation: {type: String, required: true}},
  // The newest question stays open; earlier ones fold to a line each, opened on click.
  data() { return {question: '', items: [], busy: false, note: '', timer: null, generation: 0, open: {}}; },
  watch: {investigation: {immediate: true, handler() {
    clearTimeout(this.timer); this.generation++; this.items = []; this.note = ''; this.load(this.generation);
  }}},
  beforeUnmount() { this.generation++; clearTimeout(this.timer); },
  computed: {
    ready() { const n = this.question.trim().length; return n >= 3 && n <= 500 && !this.busy; },
  },
  methods: {
    async load(generation) {
      if (!this.investigation) return;
      try {
        const {data} = await axios.get('/api/agents/ask', {params: {investigation: this.investigation}});
        if (generation !== this.generation) return;
        this.items = data.items; this.busy = data.busy;
        if (data.busy) this.timer = setTimeout(() => this.load(generation), 3000);
      } catch { if (generation === this.generation) this.note = 'Earlier answers could not be loaded. Try again.'; }
    },
    async send() {
      if (!this.ready) return;
      const generation = this.generation;
      this.busy = true; this.note = '';
      try {
        await axios.post('/api/agents/ask', {item: {investigation: this.investigation, question: this.question.trim()}});
        this.question = ''; this.open = {};
      } catch (e) {
        const reason = e.response?.data?.reason;
        this.note = reason === 'off' ? 'Questions need the agents model. Ask an administrator to set it up.' :
          reason === 'busy' ? 'Your last question is still being answered.' :
          apiError(e, 'The question could not be sent. Try again.');
      }
      if (generation === this.generation) this.load(generation);
    },
    // The answer's sources numbered once, in the order its sentences first cite
    // them: a sentence shows numbers, and the list under the answer shows titles.
    sources(q) {
      const m = new Map();
      for (const c of [...q.sentences, ...(q.settle || [])].flatMap(s => s.claims)) if (!m.has(c.href)) m.set(c.href, {href: c.href, title: c.source, n: m.size + 1});
      return m;
    },
    refs(q, claims) { const m = this.sources(q); return [...new Set(claims.map(c => c.href))].map(h => m.get(h)); },
    lockedOf(q) { return [...new Map(q.sentences.flatMap(s => s.locked).map(l => [l.href, l])).values()]; },
    isOpen(q, i) { return q.id in this.open ? this.open[q.id] : i === 0; },
    toggle(q, i) { this.open = {...this.open, [q.id]: !this.isOpen(q, i)}; },
    preview(q) {
      if (q.status === 'queued' || q.status === 'running') return 'Reading the case…';
      if (q.status === 'failed') return 'Not finished.';
      const s = q.sentences.find(x => x.text);
      return s ? s.text : q.sentences.length ? 'Rests on a sensitive file.' : (q.outcome?.reason || 'No answer.');
    },
    when(iso) { return new Date(iso).toLocaleString(undefined, {day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit'}); },
  },
  template: `<section class="ov-panel ask-panel" aria-labelledby="ask-h">
    <header>
      <h2 id="ask-h" class="text-title-large">Ask this case</h2>
      <p class="ov-muted">An agent reads every claim in the case and the files' own words, and answers in a few sentences, each with its sources. Check them; nothing here is accepted.</p>
    </header>
    <form class="ask-form" @submit.prevent="send">
      <v-text-field v-model="question" label="Your question" placeholder="Who appears in more than one source under different names?" density="comfortable" hide-details="auto" maxlength="500" :disabled="busy"></v-text-field>
      <v-btn type="submit" color="agent" variant="flat" prepend-icon="ti ti-sparkles" :disabled="!ready" :loading="busy">Ask</v-btn>
    </form>
    <p v-if="note" class="ov-muted mt-2" role="status">{{ note }}</p>
    <article v-for="(q, i) in items" :key="q.id" class="ask-q" :class="{folded: !isOpen(q, i)}">
      <button type="button" class="ask-head" :aria-expanded="isOpen(q, i)" @click="toggle(q, i)">
        <i class="ti ask-chev" :class="isOpen(q, i) ? 'ti-chevron-down' : 'ti-chevron-right'" aria-hidden="true"></i>
        <span class="ask-question" dir="auto">{{ q.question }}</span>
        <span class="ov-muted text-body-small ask-when">{{ when(q.at) }}</span>
        <span v-if="!isOpen(q, i)" class="ask-preview ov-muted text-body-small" dir="auto">{{ preview(q) }}</span>
      </button>
      <div v-if="isOpen(q, i)" class="ask-body">
      <p v-if="q.status === 'queued' || q.status === 'running'" class="ov-muted" role="status"><v-progress-circular indeterminate size="14" width="2" color="agent" class="me-2"></v-progress-circular>Reading every claim in the case to answer. This takes about a minute; you can leave the page and come back.</p>
      <p v-else-if="q.status === 'failed'" class="ov-muted">The answer could not be finished. Ask again.</p>
      <template v-else>
        <p v-if="q.sentences.length && q.sentences.every(s => !s.text)" class="ov-muted"><i class="ti ti-lock" aria-hidden="true"></i> The answer has {{ q.sentences.length }} sentence{{ q.sentences.length > 1 ? 's' : '' }} resting on <template v-for="(l, j) in lockedOf(q)" :key="l.href">{{ j ? ', ' : '' }}<a :href="l.href" dir="auto">{{ l.title }}</a></template>, marked sensitive. Open a source to read them; the look is logged.</p>
        <ol v-else-if="q.sentences.length" class="ask-lines">
          <li v-for="(s, i) in q.sentences" :key="i">
            <template v-if="s.text"><span dir="auto">{{ s.text }}</span>
              <sup class="ask-refs"><a v-for="g in refs(q, s.claims)" :key="g.href" :href="g.href" :title="g.title" :aria-label="'Source ' + g.n + ': ' + g.title">{{ g.n }}</a></sup>
              <details class="ask-claims"><summary title="Claims from one file, and files a reviewer matched as copies, count as one source.">{{ s.claims.length }} claim{{ s.claims.length > 1 ? 's' : '' }} from {{ s.origins }} separate source{{ s.origins > 1 ? 's' : '' }}</summary>
                <ul><li v-for="c in s.claims" :key="c.id"><i class="ti" :class="c.decided ? 'ti-circle-check' : 'ti-circle-dashed'" :title="c.decided ? 'accepted' : 'not yet decided'" aria-hidden="true"></i> {{ c.field }}: <span dir="auto">{{ c.value }}</span><template v-if="c.when">, {{ c.when }}</template></li></ul>
              </details>
            </template>
            <span v-else class="ov-muted"><i class="ti ti-lock" aria-hidden="true"></i> Rests on <template v-for="(l, j) in s.locked" :key="l.href">{{ j ? ', ' : '' }}<a :href="l.href" dir="auto">{{ l.title }}</a></template>, marked sensitive. Open it to read this sentence; the look is logged.</span>
          </li>
        </ol>
        <p v-else class="ov-muted">{{ q.outcome?.reason || 'No answer.' }}</p>
        <section v-if="(q.settle || []).some(x => x.text)" class="ask-settle" :aria-label="'What would settle it'">
          <h4>What would settle it</h4>
          <ul><li v-for="(x, j) in q.settle.filter(x => x.text)" :key="j"><span dir="auto">{{ x.text }}</span><sup class="ask-refs"><a v-for="g in refs(q, x.claims)" :key="g.href" :href="g.href" :title="g.title" :aria-label="'Source ' + g.n + ': ' + g.title">{{ g.n }}</a></sup></li></ul>
        </section>
        <ol v-if="q.sentences.some(s => s.text && s.claims.length)" class="ask-sources" aria-label="Sources">
          <li v-for="g in sources(q).values()" :key="g.href"><span class="ask-n">{{ g.n }}</span><a :href="g.href" dir="auto">{{ g.title }}</a></li>
        </ol>
        <p v-if="q.unread || q.over" class="ov-muted text-body-small">{{ q.unread + q.over }} claims {{ q.unread ? 'were not read in time' : 'were past what one answer reads' }}; the answer may miss them.</p>
        <p v-if="q.demo" class="ov-muted text-body-small">Demo answer from a fixed rule, no model ran.</p>
      </template>
      </div>
    </article>
  </section>`,
};
