// The few functions of Node's assert/strict that the engine checks use, for checks that run in a page.
const show = (value) => JSON.stringify(value) ?? String(value);
const same = (a, b) => Object.is(a, b) || (typeof a === 'object' && typeof b === 'object' && a !== null && b !== null
  && Object.keys(a).length === Object.keys(b).length && Object.keys(a).every((key) => key in b && same(a[key], b[key])));

function assert(value, message = 'expected something true') { if (!value) throw new Error(message); }
assert.equal = (actual, expected, message) => assert(Object.is(actual, expected), message ?? `${show(actual)} !== ${show(expected)}`);
assert.notEqual = (actual, other, message) => assert(!Object.is(actual, other), message ?? `both are ${show(actual)}`);
assert.deepEqual = (actual, expected, message) => assert(same(actual, expected), message ?? `${show(actual)} is not ${show(expected)}`);
assert.match = (text, pattern, message) => assert(pattern.test(text), message ?? `${show(text)} does not match ${pattern}`);
export default assert;
