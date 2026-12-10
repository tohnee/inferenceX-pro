const fs = require('node:fs'),
  path = require('node:path'),
  cp = require('node:child_process');
const root = path.resolve(process.argv[2]),
  here = __dirname;
const ts = require(require.resolve('typescript', { paths: [process.argv[3] || root] }));
const files = cp
  .execFileSync('git', ['-C', root, 'ls-tree', '-r', '--name-only', '-z', 'HEAD'])
  .toString()
  .split('\0')
  .filter(Boolean);
const names = new Set(files),
  code = (f) => /\.[cm]?[tj]sx?$/.test(f),
  test = (f) => /\.test\.|\.cy\.|\/(test|cypress)\//.test(f);
const rank = (g) => [...g].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
const modules = new Map(),
  counts = new Map(),
  routes = [],
  problems = [];
function group(f) {
  let u = f.split('/');
  let n = 1;
  if (u[0] === 'packages') {
    n = 3;
    if (u[2] === 'src' && ['app', 'db'].includes(u[1])) n = 4;
    if (u[1] === 'app' && u[2] === 'src' && ['components', 'lib', 'app'].includes(u[3])) n = 5;
    if (u[1] === 'skills' && u[2] === 'skills') n = 4;
  }
  return u.slice(0, Math.min(n, u.length - 1)).join('/') || '.';
}
function resolveTarget(f, s) {
  let k = s.startsWith('.')
    ? path.join(path.dirname(f), s)
    : s.startsWith('@/')
      ? 'packages/app/src/' + s.slice(2)
      : /^@semianalysisai\/inferencex-(db|constants)/.test(s)
        ? s.replace(/^@semianalysisai\/inferencex-(db|constants)/, 'packages/$1/src')
        : null;
  if (!k) return null;
  let base = k.replace(/\.js$/, '');
  for (const n of [
    k,
    base + '.ts',
    base + '.tsx',
    base + '.js',
    base + '.jsx',
    base + '.mjs',
    k + '/index.ts',
    k + '/index.tsx',
  ])
    if (names.has(n)) return n;
  return null;
}
let n = 0,
  e = 0;
for (const f of files) {
  const g = group(f);
  if (!modules.has(g)) modules.set(g, { total: 0, prod: 0, test: 0, refs: new Map() });
  const m = modules.get(g);
  m.total++;
  if (!code(f)) continue;
  n++;
  m[test(f) ? 'test' : 'prod']++;
  const src = ts.createSourceFile(
    f,
    fs.readFileSync(path.join(root, f), 'utf8'),
    ts.ScriptTarget.Latest,
    true,
  );
  if (src.parseDiagnostics.length) problems.push(f);
  const refs = new Set();
  function visit(x) {
    let s =
      ts.isImportDeclaration(x) || ts.isExportDeclaration(x)
        ? x.moduleSpecifier
        : ts.isCallExpression(x) &&
            (x.expression.kind === ts.SyntaxKind.ImportKeyword ||
              x.expression.getText(src) === 'require')
          ? x.arguments[0]
          : null;
    if (s && ts.isStringLiteralLike(s)) {
      let t = resolveTarget(f, s.text);
      if (t) refs.add(t);
    }
    ts.forEachChild(x, visit);
  }
  visit(src);
  if (!test(f))
    for (const t of refs) {
      e++;
      counts.set(t, 1 + (counts.get(t) || 0));
      const j = group(t);
      if (g !== j) m.refs.set(j, (m.refs.get(j) || 0) + 1);
    }
  if (f.startsWith('packages/app/src/app/') && /\/route\.[tj]sx?$/.test(f)) {
    let route = f
      .slice('packages/app/src/app'.length)
      .replace(/\/route\.[tj]sx?$/, '')
      .replace(/\/\([^)]*\)/g, '');
    routes.push([f, route, [...refs]]);
  }
}
function link(f, l = f) {
  return (
    '[' +
    l.replaceAll('[', '\\[').replaceAll(']', '\\]') +
    '](../InferenceX-app/' +
    encodeURI(f).replaceAll('(', '%28').replaceAll(')', '%29') +
    ')'
  );
}
const sql = files.filter((f) => /^packages\/db\/migrations[^/]*\/.*\.sql$/.test(f));
const workflows = files.filter((f) => /^\.github\/workflows\/.*\.ya?ml$/.test(f));
const short = (g) => g.replace('packages/', '').replace('/src/', '/');
const out = [
  '# InferenceX-app 模块、路由与迁移地图',
  '',
  '[返回主报告](InferenceX-app.md) · [逐文件检索](index/index.html)',
  '',
  '以本地 Git HEAD ' +
    cp.execFileSync('git', ['-C', root, 'rev-parse', 'HEAD']).toString().trim() +
    ' 为范围。统计 ' +
    files.length +
    ' 个跟踪文件，使用 TypeScript ' +
    ts.version +
    ' 解析 ' +
    n +
    ' 个 JS/TS 系列文件，出现语法诊断的文件 ' +
    problems.length +
    ' 个。从非测试文件识别到 ' +
    e +
    ' 个可解析的仓内直接引用文件对。共 ' +
    routes.length +
    ' 个 App Router 路由处理文件、' +
    sql.length +
    ' 个数据库迁移、' +
    workflows.length +
    ' 个 CI 工作流。',
  '',
  '目录分组按特性拆分。跟踪总数含素材和配置，JS/TS 列含类型声明、脚本及生成代码，测试分类按文件名和 test/cypress 目录推断。统计静态 import、export from、字面量动态 import 和 require，含类型引用，仅解析相对路径、应用别名与本地 DB/常量包。每对来源与目标文件计一次，排除测试来源统计依赖。依赖数反映变更可能影响的直接调用方数量，条件加载、隐式路由、传递依赖和动态字符串无法据此还原。复算可用 ' +
    String.fromCharCode(96) +
    'node reports/tools/app_modules.cjs InferenceX-app /path/to/dependency-workspace' +
    String.fromCharCode(96) +
    '，第三个参数为已安装锁定 TypeScript 的目录。',
  '',
  '## 1. 引用最多的共享文件',
  '',
  '|目标|直接引用文件数|',
  '|---|---:|',
  ...rank(counts)
    .slice(0, 20)
    .map(([f, c]) => '|' + link(f) + '|' + c + '|'),
  '',
  '## 2. 全部模块与主要依赖',
  '',
  '|模块|跟踪|其他 JS/TS|测试 JS/TS|引用最多的三个外部模块与文件对数|',
  '|---|---:|---:|---:|---|',
  ...[...modules].sort().map(
    ([g, m]) =>
      '|' +
      link(g) +
      '|' +
      m.total +
      '|' +
      m.prod +
      '|' +
      m.test +
      '|' +
      rank(m.refs)
        .slice(0, 3)
        .map(([f, c]) => short(f) + ' (' + c + ')')
        .join('、') +
      '|',
  ),
  '',
  '## 3. 全部路由处理文件',
  '',
  '保留动态路径段，路径由目录推导，未展开重写规则、重定向和可用方法。末列按源码首次引用顺序展示最多三个仓内依赖，完整依赖需打开入口。',
  '',
  '|路径与实现|直接仓内依赖数|首批依赖|',
  '|---|---:|---|',
  ...routes.map(
    ([f, r, d]) =>
      '|' +
      link(f, r) +
      '|' +
      d.length +
      '|' +
      d
        .slice(0, 3)
        .map((t) => link(t, path.basename(t)))
        .join('、') +
      '|',
  ),
  '',
  '## 4. 各数据库迁移与工作流',
  '',
  ...sql.map((f) => '- ' + link(f)),
  '',
  '### CI 与调度',
  '',
  ...workflows.map((f) => '- ' + link(f)),
];
fs.writeFileSync(path.join(here, '../InferenceX-app-map.md'), out.join('\n') + '\n');
