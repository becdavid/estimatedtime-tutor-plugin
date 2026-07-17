const fs = require('fs');
const path = require('path');

function createPatchContext(root) {
  function filePath(relativePath) {
    return path.join(root, relativePath);
  }

  function read(relativePath) {
    const target = filePath(relativePath);
    if (!fs.existsSync(target)) {
      throw new Error(`Estimated-time patch target is missing: ${relativePath}`);
    }
    return fs.readFileSync(target, 'utf8');
  }

  function write(relativePath, source) {
    fs.writeFileSync(filePath(relativePath), source);
  }

  function replaceOptional(source, search, replacement, label) {
    if (!source.includes(search)) {
      console.warn(`estimated-time: skipped ${label}; expected source text was not found`);
      return source;
    }
    return source.replace(search, replacement);
  }

  function replaceRequired(source, search, replacement, label) {
    if (!source.includes(search)) {
      throw new Error(`estimated-time: failed to patch ${label}; expected source text was not found`);
    }
    return source.replace(search, replacement);
  }

  function replaceRequiredRegex(source, pattern, replacement, label) {
    if (source.search(pattern) === -1) {
      throw new Error(`estimated-time: failed to patch ${label}; expected source pattern was not found`);
    }
    return source.replace(pattern, replacement);
  }

  function replaceRequiredInRange(
    source,
    startMarker,
    endMarker,
    pattern,
    replacement,
    label,
  ) {
    const start = source.indexOf(startMarker);
    if (start === -1) {
      throw new Error(`estimated-time: failed to patch ${label}; start marker was not found`);
    }
    const end = source.indexOf(endMarker, start);
    if (end === -1) {
      throw new Error(`estimated-time: failed to patch ${label}; end marker was not found`);
    }

    const before = source.slice(0, start);
    const section = source.slice(start, end);
    const after = source.slice(end);
    const found = pattern instanceof RegExp ? pattern.test(section) : section.includes(pattern);
    if (!found) {
      throw new Error(`estimated-time: failed to patch ${label}; expected source text was not found`);
    }
    return `${before}${section.replace(pattern, replacement)}${after}`;
  }

  function addImport(source, importLine) {
    return source.includes(importLine) ? source : `${importLine}\n${source}`;
  }

  return {
    addImport,
    read,
    replaceOptional,
    replaceRequired,
    replaceRequiredInRange,
    replaceRequiredRegex,
    write,
  };
}

module.exports = { createPatchContext };
