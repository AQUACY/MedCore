export function renderMarkdown(src: string): string {
  const escaped = src
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
  const lines = escaped.split('\n')
  const out: string[] = []
  let inTable = false
  for (const line of lines) {
    if (line.startsWith('|')) {
      if (!inTable) {
        out.push('<table>')
        inTable = true
      }
      const cells = line.split('|').filter((c) => c.length)
      if (cells.every((c) => /^[\s:-]+$/.test(c))) continue
      const tag = out[out.length - 1] === '<table>' ? 'th' : 'td'
      out.push('<tr>' + cells.map((c) => `<${tag}>${c.trim()}</${tag}>`).join('') + '</tr>')
      continue
    }
    if (inTable) {
      out.push('</table>')
      inTable = false
    }
    if (line.startsWith('# ')) out.push(`<h1>${line.slice(2)}</h1>`)
    else if (line.startsWith('## ')) out.push(`<h2>${line.slice(3)}</h2>`)
    else if (line.startsWith('### ')) out.push(`<h3>${line.slice(4)}</h3>`)
    else if (line.startsWith('> ')) out.push(`<blockquote>${line.slice(2)}</blockquote>`)
    else if (line.match(/^\d+\. /)) out.push(`<p class="ol">${line}</p>`)
    else if (line.startsWith('- ')) out.push(`<li>${line.slice(2).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')}</li>`)
    else if (!line.trim()) out.push('<br/>')
    else out.push(`<p>${line.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>').replace(/\*(.+?)\*/g, '<em>$1</em>')}</p>`)
  }
  if (inTable) out.push('</table>')
  return out.join('')
}
