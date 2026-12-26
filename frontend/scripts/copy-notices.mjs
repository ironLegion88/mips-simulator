// Serves the notices for the software and fonts that a built copy of the app contains; Learn links to them.
import { copyFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const frontend = join(dirname(fileURLToPath(import.meta.url)), '..');
copyFileSync(join(frontend, '..', 'THIRD-PARTY-NOTICES.md'), join(frontend, 'public', 'THIRD-PARTY-NOTICES.txt'));
