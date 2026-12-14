import fs from 'node:fs'
const lock = JSON.parse(fs.readFileSync('package-lock.json', 'utf8'))
const files = new Map()
for (const [dir, pkg] of Object.entries(lock.packages)) {
  if (!dir || pkg.dev || !fs.existsSync(dir)) continue
  const name = dir.split('node_modules/').pop()
  let names = fs.readdirSync(dir).filter((s) => /^(LICEN[SC]E|COPYING|NOTICE)/i.test(s))
  let paths = names.map((n) => dir + '/' + n)
  if (!paths.length && name.startsWith('embla-carousel')) paths = ['../../docs/licenses/embla.txt']
  if (!paths.length && name === '@fluentui/react-icons') paths = ['../../docs/licenses/fluentui-icons.txt']
  if (!paths.length) throw Error('License file required for ' + name)
  const body = paths.map((p) => fs.readFileSync(p, 'utf8').replaceAll('\r', '').trim()).join('\n')
  if (!files.has(body)) files.set(body, [])
  files.get(body).push(name + ' ' + pkg.version + ' (' + pkg.license + ')')
}
fs.writeFileSync(
  '../../docs/licenses/ui-notices.txt',
  'MapAnalyzer UI dependency notices\nIncludes production dependencies even where a module is removed by tree shaking.\n\n' +
    [...files]
      .map(([body, names]) => names.join('\n') + '\n\n' + body + '\n')
      .join('\n-------------------------\n\n'),
)
