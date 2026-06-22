#!/usr/bin/env node

const fs = require('fs');
const path = require('path');

const root = process.argv[2] || process.cwd();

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

function replaceOnce(source, search, replacement, label) {
  if (!source.includes(search)) {
    console.warn(`estimated-time: skipped ${label}; expected source text was not found`);
    return source;
  }
  return source.replace(search, replacement);
}

function addImport(source, importLine) {
  if (source.includes(importLine)) {
    return source;
  }
  return `${importLine}\n${source}`;
}

const authoringUnitEstimateImport = "import { AuthoringUnitEstimatedTime } from '@openedx/estimated-time-to-complete';";

function removeOldHeaderTitleEstimate() {
  const relativePath = 'src/course-unit/header-title/HeaderTitle.jsx';
  let source = read(relativePath);
  const oldInsertion = '      {currentItemData.category === COURSE_BLOCK_NAMES.vertical.id && (\n'
    + '        <AuthoringUnitEstimatedTime blockId={currentItemData.id} />\n'
    + '      )}\n';

  if (source.includes(oldInsertion)) {
    source = source.replace(oldInsertion, '');
  }

  if (!source.includes('<AuthoringUnitEstimatedTime')) {
    source = source.replace(`${authoringUnitEstimateImport}\n`, '');
  }

  write(relativePath, source);
}

function patchCourseUnit() {
  const relativePath = 'src/course-unit/CourseUnit.jsx';
  let source = read(relativePath);

  if (source.includes('<AuthoringUnitEstimatedTime')) {
    write(relativePath, source);
    return;
  }

  source = addImport(source, authoringUnitEstimateImport);
  source = replaceOnce(
    source,
    '          />\n'
      + '          {isUnitVerticalType && (\n'
      + '            <Sequence\n',
    '          />\n'
      + '          {isUnitVerticalType && (\n'
      + '            <AuthoringUnitEstimatedTime blockId={blockId} />\n'
      + '          )}\n'
      + '          {isUnitVerticalType && (\n'
      + '            <Sequence\n',
    'authoring unit subheader estimate',
  );

  write(relativePath, source);
}

removeOldHeaderTitleEstimate();
patchCourseUnit();

console.log('estimated-time: authoring MFE patches applied');
