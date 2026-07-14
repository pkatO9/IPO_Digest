// Source of truth for the "Format digest" Code node in ipo-digest-workflow.json.
// After editing, re-inject with: node inject-code-node.js
const { date, groups, pending_criteria } = $input.first().json;

const labelEmoji = (label) => {
  if (label === 'Closing Today') return '🔴';
  if (label === 'Day 1') return '🟢';
  if (label === 'Upcoming') return '⏳';
  return '🟡'; // Day 2+
};

const trendArrow = { up: '↑', down: '↓', flat: '→', new: '🆕' };

const verdictEmoji = {
  strong_apply: '🚀 Strong Apply',
  apply: '✅ Apply',
  watch: '👀 Watch',
  avoid: '⛔ Avoid',
  unscored: '❓ Not enough data',
};

// Legacy-Markdown special characters in IPO names would break parsing
const escapeMd = (s) => s.replace(/([_*`[])/g, '\\$1');

const fmtOpen = (iso) =>
  new Date(iso + 'T00:00:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });

const lines = [`📊 *IPO Digest — ${date}*`];

for (const group of groups) {
  lines.push('');
  lines.push(`${labelEmoji(group.label)} *${group.label}*`);
  for (const ipo of group.ipos) {
    const name = ipo.detail_url
      ? `[${escapeMd(ipo.name)}](${ipo.detail_url})`
      : `*${escapeMd(ipo.name)}*`;
    const parts = [];
    if (group.label === 'Upcoming' && ipo.open_date) parts.push(`Opens ${fmtOpen(ipo.open_date)}`);
    if (ipo.gmp == null) {
      parts.push('GMP --');
    } else {
      const pct = ipo.gmp_percent != null ? ` (${ipo.gmp_percent.toFixed(1)}%)` : '';
      parts.push(`GMP ₹${ipo.gmp}${pct} ${trendArrow[ipo.trend] ?? ''}`.trimEnd());
    }
    if (ipo.subscription_times != null) parts.push(`Sub ${ipo.subscription_times}x`);
    if (ipo.allotment_odds != null) parts.push(`Allotment odds ~${Math.round(ipo.allotment_odds * 100)}%`);
    if (ipo.price_band) parts.push(`Band ₹${ipo.price_band}`);
    if (ipo.lot_size != null) parts.push(`Lot ${ipo.lot_size}`);
    lines.push(`• ${name} — ${parts.join(' | ')}`);
    // Score line is separate: it's a verdict on the IPO, not a data point among others.
    const verdict = verdictEmoji[ipo.verdict] ?? ipo.verdict;
    const scoreText = ipo.score != null ? `${ipo.score}/100` : '--';
    const coverage = ipo.score != null ? ` (${Math.round(ipo.weight_coverage * 100)}% of live criteria)` : '';
    lines.push(`   ${verdict} — score ${scoreText}${coverage}`);
  }
}

if (pending_criteria && pending_criteria.length > 0) {
  lines.push('');
  lines.push(`_Not yet scored: ${pending_criteria.join(', ')}_`);
}

return [{ json: { message: lines.join('\n') } }];
