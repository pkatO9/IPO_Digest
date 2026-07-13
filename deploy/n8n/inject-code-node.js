// Injects format-digest.js into the "Format digest" Code node of the
// workflow JSON, stripping the header comment. Run: node inject-code-node.js
const fs = require('fs');
const path = require('path');

const dir = __dirname;
const wfPath = path.join(dir, 'ipo-digest-workflow.json');
const code = fs
  .readFileSync(path.join(dir, 'format-digest.js'), 'utf8')
  .split('\n')
  .filter((line, i) => !(i < 2 && line.startsWith('//')))
  .join('\n')
  .trim();

const wf = JSON.parse(fs.readFileSync(wfPath, 'utf8'));
wf.nodes.find((n) => n.name === 'Format digest').parameters.jsCode = code;
fs.writeFileSync(wfPath, JSON.stringify(wf, null, 2) + '\n');
console.log('injected', code.length, 'chars into', wfPath);
