export function getClassificationMeta(classification) {
  const cls = (classification || '').toLowerCase();
  if (cls === 'high') {
    return {
      label: 'High',
      className: 'bg-emerald-100 text-emerald-800 border-emerald-300'
    };
  }
  if (cls === 'medium') {
    return {
      label: 'Medium',
      className: 'bg-marigold-light text-deep-aubergine border-marigold'
    };
  }
  return {
    label: 'Low',
    className: 'bg-ice-silver text-deep-aubergine/80 border-ice-silver-dark'
  };
}

export function classifyScoreFallback(score, ranges) {
  const val = Number(score || 0);
  const highMin = ranges?.high_min ?? 0.5;
  const mediumMin = ranges?.medium_min ?? 0.35;
  if (val >= highMin) return 'High';
  if (val >= mediumMin) return 'Medium';
  return 'Low';
}
