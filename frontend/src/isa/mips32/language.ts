import type { Language } from '../types';

export const language: Language = {
  name: 'MIPS',
  id: 'mips',
  comment: '#',
  label: /^[A-Za-z_][\w.]*:\s*/,
  tokens: {
    tokenizer: {
      root: [
        [/#.*$/, 'comment'],
        [/^\s*[A-Za-z_][\w.]*:/, 'type.identifier'],
        [/^\s*(\.[a-z]+)/, 'directive'],
        [/^\s*([a-z][a-z0-9.]*)/, 'keyword'],
        [/\.[a-z]+/, 'directive'],
        [/\$[a-z0-9]+/, 'variable'],
        [/-?0x[0-9a-fA-F]+/, 'number'],
        [/-?\d+(\.\d+)?/, 'number'],
        [/"([^"\\]|\\.)*"/, 'string'],
        [/'([^'\\]|\\.)'/, 'string'],
        [/[(),]/, 'delimiter'],
        [/[A-Za-z_]\w*/, 'identifier'],
      ],
    },
  },
};
