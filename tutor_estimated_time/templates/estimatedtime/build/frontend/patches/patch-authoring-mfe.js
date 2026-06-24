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

function replaceRequired(source, search, replacement, label) {
  if (!source.includes(search)) {
    throw new Error(`estimated-time: failed to patch ${label}; expected source text was not found`);
  }
  return source.replace(search, replacement);
}

function replaceRequiredInSaveBlock(source, pattern, replacement, label) {
  const startMarker = 'export const saveBlock = (content, returnToUnit) => (dispatch, getState) => {\n';
  const start = source.indexOf(startMarker);
  if (start === -1) {
    throw new Error(`estimated-time: failed to patch ${label}; saveBlock thunk was not found`);
  }

  const end = source.indexOf('export const createBlock', start);
  if (end === -1) {
    throw new Error(`estimated-time: failed to patch ${label}; createBlock thunk boundary was not found`);
  }

  const before = source.slice(0, start);
  const saveBlock = source.slice(start, end);
  const after = source.slice(end);
  if (!pattern.test(saveBlock)) {
    throw new Error(`estimated-time: failed to patch ${label}; expected saveBlock return-to-unit call was not found`);
  }
  return `${before}${saveBlock.replace(pattern, replacement)}${after}`;
}

function addImport(source, importLine) {
  if (source.includes(importLine)) {
    return source;
  }
  return `${importLine}\n${source}`;
}

const authoringUnitEstimateImport = "import { AuthoringUnitEstimatedTime } from '@openedx/estimated-time-to-complete';";
const videoDurationSyncImport = "import { syncEstimatedTimeVideoDuration } from '@openedx/estimated-time-to-complete';";
const authoringUnitEstimateElement = "<AuthoringUnitEstimatedTime blockId={blockId} refreshKey={`${savingStatus}:${courseVerticalChildren.children.map(child => child?.blockId || child?.id || child).join(',')}`} />";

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
    source = source.replace(
      '<AuthoringUnitEstimatedTime blockId={blockId} />',
      authoringUnitEstimateElement,
    );
    source = source.replace(
      '<AuthoringUnitEstimatedTime blockId={blockId} refreshKey={savingStatus} />',
      authoringUnitEstimateElement,
    );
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
      + `            ${authoringUnitEstimateElement}\n`
      + '          )}\n'
      + '          {isUnitVerticalType && (\n'
      + '            <Sequence\n',
    'authoring unit subheader estimate',
  );

  write(relativePath, source);
}

function patchVideoSaveDurationSync() {
  const relativePath = 'src/editors/data/redux/thunkActions/app.js';
  let source = read(relativePath);

  if (source.includes('syncEstimatedTimeVideoDuration(')) {
    write(relativePath, source);
    return;
  }

  source = addImport(source, videoDurationSyncImport);
  source = replaceRequired(
    source,
    'export const saveBlock = (content, returnToUnit) => (dispatch) => {\n',
    'export const saveBlock = (content, returnToUnit) => (dispatch, getState) => {\n',
    'video save thunk state access',
  );
  source = replaceRequiredInSaveBlock(
    source,
    /([ \t]*)(?:return\s+)?returnToUnit\(response\.data\);/,
    '$1try {\n'
      + '$1  const state = getState();\n'
      + '$1  const blockType = selectors.blockType(state);\n'
      + "$1  if (blockType === 'video') {\n"
      + '$1    const videoBlockId = selectors.blockId(state);\n'
      + "$1    const videoUrl = content?.videoSource || '';\n"
      + "$1    const estimatedTimeRefreshEvent = 'estimated-time:unit-estimate-refresh';\n"
      + "$1    console.info('[Estimated Time] Authoring video save hook invoking duration sync.', {\n"
      + '$1      blockType,\n'
      + '$1      blockId: videoBlockId,\n'
      + '$1      videoUrl,\n'
      + '$1    });\n'
      + '$1    void syncEstimatedTimeVideoDuration(videoBlockId, videoUrl)\n'
      + '$1      .catch((estimatedTimeError) => {\n'
      + "$1        console.error('[Estimated Time] Authoring video duration sync promise rejected; continuing save flow.', estimatedTimeError);\n"
      + '$1      })\n'
      + '$1      .finally(() => {\n'
      + '$1        try {\n'
      + '$1          window.dispatchEvent(new CustomEvent(estimatedTimeRefreshEvent, {\n'
      + '$1            detail: { blockId: videoBlockId },\n'
      + '$1          }));\n'
      + '$1        } catch (estimatedTimeError) {\n'
      + "$1          console.error('[Estimated Time] Authoring unit estimate refresh event failed; continuing save flow.', estimatedTimeError);\n"
      + '$1        }\n'
      + '$1      });\n'
      + '$1  }\n'
      + '$1} catch (estimatedTimeError) {\n'
      + "$1  console.error('[Estimated Time] Authoring video save hook failed before sync; continuing save flow.', estimatedTimeError);\n"
      + '$1}\n'
      + '$1returnToUnit(response.data);',
    'video duration sync after save',
  );

  write(relativePath, source);
}

removeOldHeaderTitleEstimate();
patchCourseUnit();
patchVideoSaveDurationSync();

console.log('estimated-time: authoring MFE patches applied');
