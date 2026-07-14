#!/usr/bin/env node

// Tutor runs this during the learning MFE image build to bridge Teak slot gaps.
// Patches are guarded for idempotency; missing markers mean upstream source
// moved and should fail the build instead of silently omitting estimates.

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
  // Required replacements fail loudly so source drift is visible at build time.
  if (!source.includes(search)) {
    throw new Error(`estimated-time: failed to patch ${label}; expected source text was not found`);
  }
  return source.replace(search, replacement);
}

function replaceRegexOnce(source, pattern, replacement, label) {
  // Regex patches are also required; callers add their own idempotency guards.
  if (source.search(pattern) === -1) {
    throw new Error(`estimated-time: failed to patch ${label}; expected source pattern was not found`);
  }
  return source.replace(pattern, replacement);
}

function addImport(source, importLine) {
  if (source.includes(importLine)) {
    return source;
  }
  return `${importLine}\n${source}`;
}

function estimateFields(expression, indent = '          ') {
  return `${indent}estimatedTimeMinutes: ${expression}.estimated_time_minutes,\n`
    + `${indent}defaultEstimatedTimeMinutes: ${expression}.default_estimated_time_minutes,\n`
    + `${indent}overrideEstimatedTime: ${expression}.override_estimated_time,\n`
    + `${indent}showEstimatedTime: ${expression}.show_estimated_time,\n`;
}

function addEstimateFieldsAfter(source, search, guard, expression, label, indent = '          ') {
  if (source.includes(guard)) {
    return source;
  }
  return replaceOnce(
    source,
    search,
    `${search}${estimateFields(expression, indent)}`,
    label,
  );
}

function patchDesignTokenSassVariables() {
  const relativePath = 'src/index.scss';
  let source = read(relativePath);
  const customMediaImport = '@use "@openedx/paragon/styles/css/core/custom-media-breakpoints" as paragonCustomMediaBreakpoints;\n';
  const variableImport = '@use "@openedx/paragon/styles/scss/core/variables" as *;\n';

  if (!source.includes(customMediaImport) || source.includes(variableImport)) {
    return;
  }

  source = replaceOnce(
    source,
    customMediaImport,
    `${customMediaImport}${variableImport}`,
    'design token Sass variable fallbacks',
  );
  write(relativePath, source);
}

function patchCourseHomeApi() {
  const relativePath = 'src/course-home/data/api.js';
  let source = read(relativePath);

  source = addEstimateFieldsAfter(
    source,
    '          hasScheduledContent: block.has_scheduled_content,\n',
    '          hasScheduledContent: block.has_scheduled_content,\n          estimatedTimeMinutes: block.estimated_time_minutes,\n',
    'block',
    'course home course estimate fields',
  );
  source = addEstimateFieldsAfter(
    source,
    '          resumeBlock: block.resume_block,\n',
    '          resumeBlock: block.resume_block,\n          estimatedTimeMinutes: block.estimated_time_minutes,\n',
    'block',
    'course home section estimate fields',
  );
  source = addEstimateFieldsAfter(
    source,
    '          effortTime: block.effort_time,\n',
    '          effortTime: block.effort_time,\n          estimatedTimeMinutes: block.estimated_time_minutes,\n',
    'block',
    'course home sequence estimate fields',
  );

  write(relativePath, source);
}

function patchCoursewareUtils() {
  const relativePath = 'src/courseware/data/utils.js';
  let source = read(relativePath);

  source = addEstimateFieldsAfter(
    source,
    '      title: sequence.title,\n',
    '      title: sequence.title,\n      estimatedTimeMinutes: sequence.estimated_time_minutes,\n',
    'sequence',
    'learning sequence outline estimate fields',
    '      ',
  );
  source = addEstimateFieldsAfter(
    source,
    '    title: learningSequencesData.title,\n',
    '    title: learningSequencesData.title,\n    estimatedTimeMinutes: learningSequencesData.estimated_time_minutes,\n',
    'learningSequencesData',
    'learning sequence course estimate fields',
    '    ',
  );

  if (!source.includes('estimatedTimeMinutes: unit.estimated_time_minutes')) {
    source = replaceOnce(
      source,
      '      contentType: unit.type,\n',
      '      contentType: unit.type,\n'
        + '      estimatedTimeMinutes: unit.estimated_time_minutes,\n'
        + '      defaultEstimatedTimeMinutes: unit.default_estimated_time_minutes,\n'
        + '      overrideEstimatedTime: unit.override_estimated_time,\n'
        + '      showEstimatedTime: unit.show_estimated_time,\n',
      'sequence metadata unit estimate fields',
    );
  }

  if (!source.includes('          sequenceIds: block.children || [],\n          estimatedTimeMinutes: block.estimated_time_minutes,\n')) {
    source = replaceOnce(
      source,
      '          sequenceIds: block.children || [],\n',
      '          sequenceIds: block.children || [],\n'
        + estimateFields('block'),
      'courseware navigation section estimate fields',
    );
  }
  if (!source.includes('          unitIds: block.children || [],\n          estimatedTimeMinutes: block.estimated_time_minutes,\n')) {
    source = replaceOnce(
      source,
      '          unitIds: block.children || [],\n',
      '          unitIds: block.children || [],\n'
        + estimateFields('block'),
      'courseware navigation sequence estimate fields',
    );
  }
  if (!source.includes('          icon: block.icon,\n          id: block.id,\n          title: block.display_name,\n          type: block.type,\n          estimatedTimeMinutes: block.estimated_time_minutes,\n')) {
    source = replaceOnce(
      source,
      '          icon: block.icon,\n          id: block.id,\n          title: block.display_name,\n          type: block.type,\n',
      '          icon: block.icon,\n          id: block.id,\n          title: block.display_name,\n          type: block.type,\n'
        + estimateFields('block'),
      'courseware navigation unit estimate fields',
    );
  }

  write(relativePath, source);
}

function patchUnitTitleSlot() {
  const relativePath = 'src/plugin-slots/UnitTitleSlot/index.jsx';
  let source = read(relativePath);
  if (source.includes('@openedx/estimated-time-to-complete')) {
    write(relativePath, source);
    return;
  }

  source = addImport(
    source,
    "import { UnitEstimatedTime } from '@openedx/estimated-time-to-complete';",
  );
  source = replaceOnce(
    source,
    '      </div>\n'
      + '      <p className="sr-only">{formatMessage(messages.headerPlaceholder)}</p>\n',
    '      </div>\n'
      + '      <UnitEstimatedTime unit={unit} />\n'
      + '      <p className="sr-only">{formatMessage(messages.headerPlaceholder)}</p>\n',
    'unit title estimate before bookmark',
  );

  write(relativePath, source);
}

function patchSidebarUnit() {
  const relativePath = 'src/courseware/course/sidebar/sidebars/course-outline/components/SidebarUnit.jsx';
  let source = read(relativePath);
  if (source.includes('@openedx/estimated-time-to-complete')) {
    write(relativePath, source);
    return;
  }

  source = addImport(
    source,
    "import { EstimatedTimeForBlock } from '@openedx/estimated-time-to-complete';",
  );
  source = replaceRegexOnce(
    source,
    /          <span className="align-middle">\s*\{title\}\s*<\/span>\n/,
    '          <span className="align-middle">\n'
      + '            {title}\n'
      + '          </span>\n'
      + '          <EstimatedTimeForBlock\n'
      + '            block={Object.assign({}, unit, { courseId })}\n'
      + '            labelPrefix={`${title} estimated time`}\n'
      + '            className="estimated-time-sidebar-unit ml-2"\n'
      + '          />\n',
    'sidebar unit badge',
  );
  if (!source.includes('estimatedTimeMinutes: PropTypes.oneOfType')) {
    source = replaceOnce(
      source,
      '    title: PropTypes.string,\n',
      '    title: PropTypes.string,\n'
        + '    estimatedTimeMinutes: PropTypes.oneOfType([PropTypes.number, PropTypes.string]),\n'
        + '    defaultEstimatedTimeMinutes: PropTypes.oneOfType([PropTypes.number, PropTypes.string]),\n'
        + '    overrideEstimatedTime: PropTypes.bool,\n'
        + '    showEstimatedTime: PropTypes.bool,\n',
      'sidebar unit prop types',
    );
  }

  write(relativePath, source);
}

function patchSidebarSection() {
  const relativePath = 'src/courseware/course/sidebar/sidebars/course-outline/components/SidebarSection.jsx';
  let source = read(relativePath);
  if (source.includes('@openedx/estimated-time-to-complete')) {
    write(relativePath, source);
    return;
  }

  source = addImport(
    source,
    "import { EstimatedTimeForBlock } from '@openedx/estimated-time-to-complete';",
  );
  source = replaceOnce(
    source,
    'const SidebarSection = ({ section, handleSelectSection }) => {\n',
    'const SidebarSection = ({ courseId, section, handleSelectSection }) => {\n',
    'sidebar section course id prop',
  );
  source = replaceOnce(
    source,
    '      <div className="col-10 ml-3 p-0 flex-grow-1 text-dark-500 text-left text-break">\n',
    '      <div className="col-10 ml-3 p-0 d-flex flex-column flex-grow-1 text-dark-500 text-left text-break">\n',
    'sidebar section layout',
  );
  source = replaceOnce(
    source,
    '        {title}\n'
      + '        <span className="sr-only">\n',
    '        <span>{title}</span>\n'
      + '        <EstimatedTimeForBlock\n'
      + '          block={Object.assign({}, section, { courseId })}\n'
      + '          labelPrefix={`${title} estimated time`}\n'
      + '          className="estimated-time-sidebar-section mt-1 align-self-start"\n'
      + '        />\n'
      + '        <span className="sr-only">\n',
    'sidebar section badge',
  );
  if (!source.includes('estimatedTimeMinutes: PropTypes.oneOfType')) {
    source = replaceOnce(
      source,
      '    title: PropTypes.string,\n',
      '    title: PropTypes.string,\n'
        + '    estimatedTimeMinutes: PropTypes.oneOfType([PropTypes.number, PropTypes.string]),\n'
        + '    defaultEstimatedTimeMinutes: PropTypes.oneOfType([PropTypes.number, PropTypes.string]),\n'
        + '    overrideEstimatedTime: PropTypes.bool,\n'
        + '    showEstimatedTime: PropTypes.bool,\n',
      'sidebar section prop types',
    );
  }
  if (!source.includes('courseId: PropTypes.string,')) {
    source = replaceOnce(
      source,
      'SidebarSection.propTypes = {\n',
      'SidebarSection.propTypes = {\n'
        + '  courseId: PropTypes.string,\n',
      'sidebar section course id prop types',
    );
  }

  write(relativePath, source);
}

function patchSidebarSequence() {
  const relativePath = 'src/courseware/course/sidebar/sidebars/course-outline/components/SidebarSequence.jsx';
  let source = read(relativePath);
  if (source.includes('@openedx/estimated-time-to-complete')) {
    write(relativePath, source);
    return;
  }

  source = addImport(
    source,
    "import { EstimatedTimeForBlock } from '@openedx/estimated-time-to-complete';",
  );
  source = replaceOnce(
    source,
    '        {specialExamInfo && <span className="align-middle small text-muted">{specialExamInfo}</span>}\n',
    '        {specialExamInfo && <span className="align-middle small text-muted">{specialExamInfo}</span>}\n'
      + '        <EstimatedTimeForBlock\n'
      + '          block={Object.assign({}, sequence, { courseId })}\n'
      + '          labelPrefix={`${title} estimated time`}\n'
      + '          className="estimated-time-sidebar-sequence mt-1 align-self-start"\n'
      + '        />\n',
    'sidebar sequence badge',
  );
  if (!source.includes('estimatedTimeMinutes: PropTypes.oneOfType')) {
    source = replaceOnce(
      source,
      '    title: PropTypes.string,\n',
      '    title: PropTypes.string,\n'
        + '    estimatedTimeMinutes: PropTypes.oneOfType([PropTypes.number, PropTypes.string]),\n'
        + '    defaultEstimatedTimeMinutes: PropTypes.oneOfType([PropTypes.number, PropTypes.string]),\n'
        + '    overrideEstimatedTime: PropTypes.bool,\n'
        + '    showEstimatedTime: PropTypes.bool,\n',
      'sidebar sequence prop types',
    );
  }

  write(relativePath, source);
}

function patchSectionTitle() {
  const relativePath = 'src/course-home/outline-tab/section-outline/SectionTitle.tsx';
  let source = read(relativePath);
  if (source.includes('@openedx/estimated-time-to-complete')) {
    write(relativePath, source);
    return;
  }

  source = addImport(
    source,
    "import { EstimatedTimeForBlock } from '@openedx/estimated-time-to-complete';",
  );
  source = replaceOnce(
    source,
    '  title: string;\n'
      + '}\n',
    '  title: string;\n'
      + '  courseId: string;\n'
      + '  section: object;\n'
      + '}\n',
    'course home section title type fields',
  );
  source = replaceOnce(
    source,
    'const SectionTitle: React.FC<Props> = ({ complete, hideFromTOC, title }) => {\n',
    'const SectionTitle: React.FC<Props> = ({ complete, hideFromTOC, title, courseId, section }) => {\n',
    'course home section title props',
  );
  source = replaceOnce(
    source,
    '        <span className="align-middle col-6">{title}</span>\n',
    '        <span className="align-middle col-6">{title}</span>\n'
      + '        <EstimatedTimeForBlock\n'
      + '          block={Object.assign({}, section, { courseId })}\n'
      + '          labelPrefix={`${title} estimated time`}\n'
      + '          className="estimated-time-course-home-section ml-2"\n'
      + '        />\n',
    'course home section badge',
  );

  write(relativePath, source);
}

function patchSection() {
  const relativePath = 'src/course-home/outline-tab/section-outline/Section.tsx';
  let source = read(relativePath);
  if (source.includes('hideFromTOC, title, courseId, section')) {
    write(relativePath, source);
    return;
  }

  source = replaceOnce(
    source,
    '        title={<SectionTitle {...{ complete, hideFromTOC, title }} />}\n',
    '        title={<SectionTitle {...{ complete, hideFromTOC, title, courseId, section }} />}\n',
    'course home section estimate props',
  );

  write(relativePath, source);
}

function patchSequenceTitle() {
  const relativePath = 'src/course-home/outline-tab/section-outline/SequenceTitle.tsx';
  let source = read(relativePath);
  if (source.includes('@openedx/estimated-time-to-complete')) {
    write(relativePath, source);
    return;
  }

  source = addImport(
    source,
    "import { EstimatedTimeForBlock } from '@openedx/estimated-time-to-complete';",
  );
  if (source.includes('    effortTime?: number;\n  };\n')) {
    source = replaceOnce(
      source,
      '    effortTime?: number;\n  };\n',
      '    effortTime?: number;\n'
        + '    estimatedTimeMinutes?: number;\n'
        + '    defaultEstimatedTimeMinutes?: number;\n'
        + '    overrideEstimatedTime?: boolean;\n'
        + '    showEstimatedTime?: boolean;\n'
        + '  };\n',
      'sequence title type fields',
    );
  }
  source = replaceOnce(
    source,
    '        <span className="align-middle">{displayTitle}</span>\n',
    '        <span className="align-middle">{displayTitle}</span>\n'
      + '        <EstimatedTimeForBlock\n'
      + '          block={Object.assign({}, sequence, { courseId })}\n'
      + '          labelPrefix={`${title} estimated time`}\n'
      + '          className="estimated-time-course-home-sequence ml-2"\n'
      + '        />\n',
    'course home sequence badge',
  );

  write(relativePath, source);
}

function patchOutlineTab() {
  const relativePath = 'src/course-home/outline-tab/OutlineTab.jsx';
  let source = read(relativePath);
  if (source.includes('EstimatedTimeForBlock')) {
    write(relativePath, source);
    return;
  }

  source = addImport(
    source,
    "import { EstimatedTimeForBlock } from '@openedx/estimated-time-to-complete';",
  );
  source = replaceOnce(
    source,
    '          <div role="heading" aria-level="1" className="h2">{title}</div>\n',
    '          <div role="heading" aria-level="1" className="h2">{title}</div>\n'
      + '          {rootCourseId && (\n'
      + '            <EstimatedTimeForBlock\n'
              + '              block={Object.assign({}, courses[rootCourseId], { id: rootCourseId })}\n'
              + '              display="text"\n'
              + '              textPrefix="Estimated time"\n'
              + '              className="small font-italic text-info-500 mt-1 mb-3"\n'
              + '            />\n'
      + '          )}\n',
    'course aggregate estimate',
  );

  write(relativePath, source);
}

patchDesignTokenSassVariables();
patchCourseHomeApi();
patchCoursewareUtils();
patchUnitTitleSlot();
patchSidebarSection();
patchSidebarUnit();
patchSidebarSequence();
patchSection();
patchSectionTitle();
patchSequenceTitle();
patchOutlineTab();

console.log('estimated-time: learning MFE patches applied');
