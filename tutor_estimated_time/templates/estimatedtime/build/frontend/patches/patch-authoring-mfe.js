#!/usr/bin/env node

// Tutor runs this during the authoring MFE image build to add estimate surfaces
// where Teak slots do not expose enough context. Required patches fail loudly
// when upstream source moves; guarded patches remain idempotent across rebuilds.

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
  // Optional compatibility patches may be absent in newer authoring MFE sources.
  if (!source.includes(search)) {
    console.warn(`estimated-time: skipped ${label}; expected source text was not found`);
    return source;
  }
  return source.replace(search, replacement);
}

function replaceRequired(source, search, replacement, label) {
  // Required replacements fail the image build rather than ship a partial patch.
  if (!source.includes(search)) {
    throw new Error(`estimated-time: failed to patch ${label}; expected source text was not found`);
  }
  return source.replace(search, replacement);
}

function replaceRequiredInSaveBlock(source, pattern, replacement, label) {
  // Scope this regex to the save thunk so similarly shaped calls stay untouched.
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

function replaceRequiredInRange(source, startMarker, endMarker, pattern, replacement, label) {
  // Range-limited replacement keeps patches stable across nearby source changes.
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
  if (!section.includes(pattern)) {
    throw new Error(`estimated-time: failed to patch ${label}; expected source text was not found`);
  }
  return `${before}${section.replace(pattern, replacement)}${after}`;
}

function replaceRequiredRegexInRange(source, startMarker, endMarker, pattern, replacement, label) {
  // Regex is used only inside a known component/thunk boundary.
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
  if (!pattern.test(section)) {
    throw new Error(`estimated-time: failed to patch ${label}; expected source text was not found`);
  }
  return `${before}${section.replace(pattern, replacement)}${after}`;
}

function addImport(source, importLine) {
  if (source.includes(importLine)) {
    return source;
  }
  return `${importLine}\n${source}`;
}

const authoringUnitEstimateImport = "import { AuthoringUnitEstimatedTime } from '@openedx/estimated-time-to-complete';";
const authoringRefreshImport = "import { requestAuthoringUnitEstimateRefresh } from '@openedx/estimated-time-to-complete';";
const videoDurationSyncImport = "import { requestAuthoringUnitEstimateRefresh, syncEstimatedTimeVideoDuration } from '@openedx/estimated-time-to-complete';";
const courseUnitStatusRefreshImport = "import { AUTHORING_COURSE_UNIT_STATUS_REFRESH_EVENT } from '@openedx/estimated-time-to-complete';";
const courseUnitStatusPlatformImport = "import { camelCaseObject, getConfig } from '@edx/frontend-platform';";
const courseUnitStatusAuthImport = "import { getAuthenticatedHttpClient } from '@edx/frontend-platform/auth';";
const reactHooksImport = "import { useEffect, useState } from 'react';";
const authoringUnitEstimateElement = "<AuthoringUnitEstimatedTime blockId={blockId} refreshKey={courseVerticalChildren.children.map(child => child?.blockId || child?.id || child).join(',')} />";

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
    source = source.replace(
      "<AuthoringUnitEstimatedTime blockId={blockId} refreshKey={`${savingStatus}:${courseVerticalChildren.children.map(child => child?.blockId || child?.id || child).join(',')}`} />",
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
      + "$1          requestAuthoringUnitEstimateRefresh({ blockId: videoBlockId, reason: 'video-save' });\n"
      + '$1        } catch (estimatedTimeError) {\n'
      + "$1          console.error('[Estimated Time] Authoring unit estimate refresh failed after video save; continuing save flow.', estimatedTimeError);\n"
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

function patchCourseUnitDataThunks() {
  const relativePath = 'src/course-unit/data/thunk.js';
  let source = read(relativePath);

  source = addImport(source, authoringRefreshImport);

  if (!source.includes("reason: 'xblock-created'")) {
    source = replaceRequiredRegexInRange(
      source,
      'export function createNewCourseXBlock',
      'export function fetchCourseVerticalChildrenData',
      /([ \t]*)dispatch\(updateCourseVerticalChildren\(courseVerticalChildrenData\)\);\n/,
      '$1dispatch(updateCourseVerticalChildren(courseVerticalChildrenData));\n'
        + '$1try {\n'
        + "$1  requestAuthoringUnitEstimateRefresh({ blockId, reason: 'xblock-created' });\n"
        + '$1} catch (estimatedTimeError) {\n'
        + "$1  console.error('[Estimated Time] Authoring unit estimate refresh failed after xblock create; continuing content flow.', estimatedTimeError);\n"
        + '$1}\n',
      'authoring unit estimate refresh after xblock create',
    );
  }

  if (!source.includes("reason: 'xblock-deleted'")) {
    source = replaceRequiredRegexInRange(
      source,
      'export function deleteUnitItemQuery',
      'export function duplicateUnitItemQuery',
      /([ \t]*)await\s+deleteUnitItem\(xblockId\);\n/,
      '$1await deleteUnitItem(xblockId);\n'
        + '$1try {\n'
        + "$1  requestAuthoringUnitEstimateRefresh({ blockId: itemId, reason: 'xblock-deleted' });\n"
        + '$1} catch (estimatedTimeError) {\n'
        + "$1  console.error('[Estimated Time] Authoring unit estimate refresh failed after xblock delete; continuing content flow.', estimatedTimeError);\n"
        + '$1}\n',
      'authoring unit estimate refresh after xblock delete',
    );
  }

  if (!source.includes("reason: 'xblock-duplicated'")) {
    source = replaceRequiredRegexInRange(
      source,
      'export function duplicateUnitItemQuery',
      'export function getCourseOutlineInfoQuery',
      /([ \t]*)dispatch\(updateCourseVerticalChildren\(courseVerticalChildrenData\)\);\n/,
      '$1dispatch(updateCourseVerticalChildren(courseVerticalChildrenData));\n'
        + '$1try {\n'
        + "$1  requestAuthoringUnitEstimateRefresh({ blockId: itemId, reason: 'xblock-duplicated' });\n"
        + '$1} catch (estimatedTimeError) {\n'
        + "$1  console.error('[Estimated Time] Authoring unit estimate refresh failed after xblock duplicate; continuing content flow.', estimatedTimeError);\n"
        + '$1}\n',
      'authoring unit estimate refresh after xblock duplicate',
    );
  }

  write(relativePath, source);
}

function patchPublishControlsStatusRefresh() {
  const relativePath = 'src/course-unit/sidebar/PublishControls.tsx';
  let source = read(relativePath);
  const oldDirectStatusRefresh = '            void getEstimatedTimeCourseUnitData(blockId)\n'
    + '              .then((courseUnit) => {\n'
    + '                dispatch(fetchEstimatedTimeCourseItemSuccess(courseUnit));\n'
    + '              })\n'
    + '              .catch((estimatedTimeError) => {\n'
    + "                console.error('[Estimated Time] Studio publish status refresh request failed after estimated-time update; continuing content flow.', estimatedTimeError);\n"
    + '              });';
  // Estimated-time saves update XBlock metadata, but Studio publish status may
  // lag. Mark the local unit as draft immediately, then reconcile with Studio.
  const directStatusRefresh = '            const currentCourseUnit = estimatedTimeUnitDataOverride || unitData;\n'
    + '            const optimisticCourseUnit = {\n'
    + '              ...currentCourseUnit,\n'
    + '              hasChanges: true,\n'
    + "              visibilityState: currentCourseUnit?.published ? 'needs_attention' : currentCourseUnit?.visibilityState,\n"
    + '            };\n'
    + '            setEstimatedTimeUnitDataOverride(optimisticCourseUnit);\n'
    + "            console.info('[Estimated Time] Optimistically marked Studio publish status as draft after estimated-time update.', {\n"
    + '              blockId,\n'
    + '              reason: detail.reason,\n'
    + '              published: currentCourseUnit?.published,\n'
    + '              previousVisibilityState: currentCourseUnit?.visibilityState,\n'
    + '              nextVisibilityState: optimisticCourseUnit.visibilityState,\n'
    + '            });\n'
    + '            dispatch({\n'
    + "              type: 'courseUnit/fetchCourseItemSuccess',\n"
    + '              payload: optimisticCourseUnit,\n'
    + '            });\n'
    + '\n'
    + '            void getAuthenticatedHttpClient()\n'
    + '              .get(`${getConfig().STUDIO_BASE_URL}/xblock/container/${blockId}`)\n'
    + '              .then(({ data }) => {\n'
    + '                const refreshedCourseUnit = camelCaseObject(data);\n'
    + '                if (!refreshedCourseUnit.hasChanges) {\n'
    + "                  console.info('[Estimated Time] Studio publish status refresh returned stale published status; keeping optimistic draft state.', {\n"
    + '                    blockId,\n'
    + '                    reason: detail.reason,\n'
    + '                    refreshedHasChanges: refreshedCourseUnit.hasChanges,\n'
    + '                    refreshedVisibilityState: refreshedCourseUnit.visibilityState,\n'
    + '                  });\n'
    + '                  return;\n'
    + '                }\n'
    + '                const normalizedCourseUnit = {\n'
    + '                  ...refreshedCourseUnit,\n'
    + '                  visibilityState: refreshedCourseUnit.published && refreshedCourseUnit.visibilityState === \'live\'\n'
    + "                    ? 'needs_attention'\n"
    + '                    : refreshedCourseUnit.visibilityState,\n'
    + '                };\n'
    + '                setEstimatedTimeUnitDataOverride(normalizedCourseUnit);\n'
    + "                console.info('[Estimated Time] Studio publish status refresh succeeded after estimated-time update.', {\n"
    + '                  blockId,\n'
    + '                  reason: detail.reason,\n'
    + '                  hasChanges: normalizedCourseUnit.hasChanges,\n'
    + '                  visibilityState: normalizedCourseUnit.visibilityState,\n'
    + '                });\n'
    + '                dispatch({\n'
    + "                  type: 'courseUnit/fetchCourseItemSuccess',\n"
    + '                  payload: normalizedCourseUnit,\n'
    + '                });\n'
    + '              })\n'
    + '              .catch((estimatedTimeError) => {\n'
    + "                console.error('[Estimated Time] Studio publish status refresh request failed after estimated-time update; continuing content flow.', estimatedTimeError);\n"
    + '              });';

  source = source.replace(
    "import { editCourseUnitVisibilityAndData, fetchCourseUnitQuery } from '../data/thunk';",
    "import { editCourseUnitVisibilityAndData } from '../data/thunk';",
  );
  source = source.replace(
    "import { getCourseUnitData as getEstimatedTimeCourseUnitData } from '../data/api';\n",
    '',
  );
  source = source.replace(
    "import { fetchCourseItemSuccess as fetchEstimatedTimeCourseItemSuccess } from '../data/slice';\n",
    '',
  );
  source = source.replace("import { useEffect } from 'react';", reactHooksImport);
  source = addImport(source, courseUnitStatusRefreshImport);
  source = addImport(source, courseUnitStatusPlatformImport);
  source = addImport(source, courseUnitStatusAuthImport);
  source = addImport(source, reactHooksImport);

  if (!source.includes('estimatedTimeUnitDataOverride')) {
    source = replaceRequired(
      source,
      '  const unitData = useSelector(getCourseUnitData);\n'
        + '  const {\n',
      '  const unitData = useSelector(getCourseUnitData);\n'
        + '  const [estimatedTimeUnitDataOverride, setEstimatedTimeUnitDataOverride] = useState<Record<string, any> | null>(null);\n'
        + '  const effectiveUnitData = estimatedTimeUnitDataOverride || unitData;\n'
        + '  const {\n',
      'publish status local unit data override state',
    );
    source = replaceRequired(
      source,
      '  } = useCourseUnitData(unitData);\n',
      '  } = useCourseUnitData(effectiveUnitData);\n',
      'publish status local unit data override hook',
    );
  }

  if (!source.includes('unitDataOverride={estimatedTimeUnitDataOverride}')) {
    source = replaceRequired(
      source,
      '      <SidebarHeader\n'
        + '        title={title}\n'
        + '        visibilityState={visibilityState}\n'
        + '      />\n',
      '      <SidebarHeader\n'
        + '        title={title}\n'
        + '        visibilityState={visibilityState}\n'
        + '        unitDataOverride={estimatedTimeUnitDataOverride}\n'
        + '      />\n',
      'publish status sidebar header override prop',
    );
    source = replaceRequired(
      source,
      '      <SidebarBody\n'
        + '        releaseLabel={releaseLabel}\n'
        + '        visibleToStaffOnly={visibleToStaffOnly}\n'
        + '      />\n',
      '      <SidebarBody\n'
        + '        releaseLabel={releaseLabel}\n'
        + '        visibleToStaffOnly={visibleToStaffOnly}\n'
        + '        unitDataOverride={estimatedTimeUnitDataOverride}\n'
        + '      />\n',
      'publish status sidebar body override prop',
    );
    source = replaceRequired(
      source,
      '      <SidebarFooter\n'
        + '        locationId={locationId}\n'
        + '        openDiscardModal={openDiscardModal}\n',
      '      <SidebarFooter\n'
        + '        locationId={locationId}\n'
        + '        unitDataOverride={estimatedTimeUnitDataOverride}\n'
        + '        openDiscardModal={openDiscardModal}\n',
      'publish status sidebar footer override prop',
    );
  }

  if (!source.includes('setEstimatedTimeUnitDataOverride(null);')) {
    source = replaceRequired(
      source,
      '  const handleCourseUnitVisibility = () => {\n'
        + '    closeVisibleModal();\n',
      '  const handleCourseUnitVisibility = () => {\n'
        + '    closeVisibleModal();\n'
        + '    setEstimatedTimeUnitDataOverride(null);\n',
      'publish status clear override on visibility save',
    );
    source = replaceRequired(
      source,
      '  const handleCourseUnitDiscardChanges = () => {\n'
        + '    closeDiscardModal();\n',
      '  const handleCourseUnitDiscardChanges = () => {\n'
        + '    closeDiscardModal();\n'
        + '    setEstimatedTimeUnitDataOverride(null);\n',
      'publish status clear override on discard',
    );
    source = replaceRequired(
      source,
      '  const handleCourseUnitPublish = () => {\n'
        + '    dispatch(editCourseUnitVisibilityAndData(blockId, PUBLISH_TYPES.makePublic));\n',
      '  const handleCourseUnitPublish = () => {\n'
        + '    setEstimatedTimeUnitDataOverride(null);\n'
        + '    dispatch(editCourseUnitVisibilityAndData(blockId, PUBLISH_TYPES.makePublic));\n',
      'publish status clear override on publish',
    );
  }

  if (source.includes('refreshEstimatedTimeCourseUnitStatus')) {
    if (source.includes('            dispatch(fetchCourseUnitQuery(blockId));')) {
      source = replaceRequired(
        source,
        '            dispatch(fetchCourseUnitQuery(blockId));',
        directStatusRefresh,
        'publish status refresh direct api dispatch',
      );
    }
    if (source.includes('            void getEstimatedTimeCourseUnitData(blockId)')) {
      source = replaceRequired(
        source,
        oldDirectStatusRefresh,
        directStatusRefresh,
        'publish status refresh authenticated api dispatch',
      );
    }
    if (
      source.includes('            void getAuthenticatedHttpClient()')
      && !source.includes('const optimisticCourseUnit = {')
    ) {
      source = replaceRequiredRegexInRange(
        source,
        'const refreshEstimatedTimeCourseUnitStatus = (event: Event) => {',
        '    window.addEventListener(AUTHORING_COURSE_UNIT_STATUS_REFRESH_EVENT, refreshEstimatedTimeCourseUnitStatus);',
        /            void getAuthenticatedHttpClient\(\)\n(?:              .*\n)*?              \}\);/,
        directStatusRefresh,
        'publish status refresh optimistic api dispatch',
      );
    }
    source = source.replace('  }, [blockId, dispatch]);', '  }, [blockId, dispatch, estimatedTimeUnitDataOverride, unitData]);');
    source = source.replace('  }, [blockId, dispatch, unitData]);', '  }, [blockId, dispatch, estimatedTimeUnitDataOverride, unitData]);');
    write(relativePath, source);
    return;
  }

  source = replaceRequired(
    source,
    '  const dispatch = useDispatch();\n\n'
      + '  const handleCourseUnitVisibility = () => {\n',
    '  const dispatch = useDispatch();\n\n'
      + '  useEffect(() => {\n'
      + "    if (typeof window === 'undefined' || !blockId) {\n"
      + '      return undefined;\n'
      + '    }\n\n'
      + '    let timeoutId: number | undefined;\n\n'
      + '    const refreshEstimatedTimeCourseUnitStatus = (event: Event) => {\n'
      + '      try {\n'
      + '        const detail = (event as CustomEvent<{ blockId?: string, reason?: string }>).detail || {};\n'
      + '        if (detail.blockId && detail.blockId !== blockId) {\n'
      + '          return;\n'
      + '        }\n\n'
      + '        if (timeoutId) {\n'
      + '          window.clearTimeout(timeoutId);\n'
      + '        }\n\n'
      + '        timeoutId = window.setTimeout(() => {\n'
      + '          try {\n'
      + "            console.info('[Estimated Time] Refreshing Studio publish status after estimated-time update.', {\n"
      + '              blockId,\n'
      + '              reason: detail.reason,\n'
      + '            });\n'
      + directStatusRefresh
      + '\n'
      + '          } catch (estimatedTimeError) {\n'
      + "            console.error('[Estimated Time] Studio publish status refresh failed after estimated-time update; continuing content flow.', estimatedTimeError);\n"
      + '          }\n'
      + '        }, 150);\n'
      + '      } catch (estimatedTimeError) {\n'
      + "        console.error('[Estimated Time] Studio publish status refresh event handler failed; continuing content flow.', estimatedTimeError);\n"
      + '      }\n'
      + '    };\n\n'
      + '    window.addEventListener(AUTHORING_COURSE_UNIT_STATUS_REFRESH_EVENT, refreshEstimatedTimeCourseUnitStatus);\n'
      + '    return () => {\n'
      + '      if (timeoutId) {\n'
      + '        window.clearTimeout(timeoutId);\n'
      + '      }\n'
      + '      window.removeEventListener(AUTHORING_COURSE_UNIT_STATUS_REFRESH_EVENT, refreshEstimatedTimeCourseUnitStatus);\n'
      + '    };\n'
      + '  }, [blockId, dispatch, estimatedTimeUnitDataOverride, unitData]);\n\n'
      + '  const handleCourseUnitVisibility = () => {\n',
    'estimated-time publish status refresh listener',
  );

  write(relativePath, source);
}

function patchSidebarHeaderStatusOverride() {
  const relativePath = 'src/course-unit/sidebar/components/SidebarHeader.jsx';
  let source = read(relativePath);

  if (!source.includes('unitDataOverride')) {
    source = replaceRequired(
      source,
      'const SidebarHeader = ({ title, visibilityState, displayUnitLocation }) => {\n',
      'const SidebarHeader = ({ title, visibilityState, displayUnitLocation, unitDataOverride }) => {\n',
      'sidebar header estimated-time unit data override prop',
    );
    source = replaceRequired(
      source,
      '  const { hasChanges, published } = useSelector(getCourseUnitData);\n',
      '  const selectedUnitData = useSelector(getCourseUnitData);\n'
        + '  const { hasChanges, published } = unitDataOverride || selectedUnitData;\n',
      'sidebar header estimated-time unit data override selector',
    );
    source = replaceRequired(
      source,
      '  displayUnitLocation: PropTypes.bool,\n',
      '  displayUnitLocation: PropTypes.bool,\n'
        + '  unitDataOverride: PropTypes.shape({\n'
        + '    hasChanges: PropTypes.bool,\n'
        + '    published: PropTypes.bool,\n'
        + '  }),\n',
      'sidebar header estimated-time unit data override prop type',
    );
    source = replaceRequired(
      source,
      '  displayUnitLocation: false,\n',
      '  displayUnitLocation: false,\n'
        + '  unitDataOverride: null,\n',
      'sidebar header estimated-time unit data override default prop',
    );
  }

  write(relativePath, source);
}

function patchSidebarBodyStatusOverride() {
  const relativePath = 'src/course-unit/sidebar/components/SidebarBody.jsx';
  let source = read(relativePath);

  if (!source.includes('unitDataOverride')) {
    source = replaceRequired(
      source,
      '  locationId,\n'
        + '  visibleToStaffOnly,\n'
        + '}) => {\n',
      '  locationId,\n'
        + '  visibleToStaffOnly,\n'
        + '  unitDataOverride,\n'
        + '}) => {\n',
      'sidebar body estimated-time unit data override prop',
    );
    source = replaceRequired(
      source,
      '  const {\n'
        + '    editedOn,\n'
        + '    editedBy,\n'
        + '    hasChanges,\n'
        + '    publishedBy,\n'
        + '    publishedOn,\n'
        + '  } = useSelector(getCourseUnitData);\n',
      '  const selectedUnitData = useSelector(getCourseUnitData);\n'
        + '  const {\n'
        + '    editedOn,\n'
        + '    editedBy,\n'
        + '    hasChanges,\n'
        + '    publishedBy,\n'
        + '    publishedOn,\n'
        + '  } = unitDataOverride || selectedUnitData;\n',
      'sidebar body estimated-time unit data override selector',
    );
    source = replaceRequired(
      source,
      '  visibleToStaffOnly: PropTypes.bool,\n',
      '  visibleToStaffOnly: PropTypes.bool,\n'
        + '  unitDataOverride: PropTypes.shape({\n'
        + '    editedOn: PropTypes.string,\n'
        + '    editedBy: PropTypes.string,\n'
        + '    hasChanges: PropTypes.bool,\n'
        + '    publishedBy: PropTypes.string,\n'
        + '    publishedOn: PropTypes.string,\n'
        + '  }),\n',
      'sidebar body estimated-time unit data override prop type',
    );
    source = replaceRequired(
      source,
      '  visibleToStaffOnly: false,\n',
      '  visibleToStaffOnly: false,\n'
        + '  unitDataOverride: null,\n',
      'sidebar body estimated-time unit data override default prop',
    );
  }

  write(relativePath, source);
}

function patchSidebarFooterStatusOverride() {
  const relativePath = 'src/course-unit/sidebar/components/sidebar-footer/index.tsx';
  let source = read(relativePath);

  if (!source.includes('unitDataOverride')) {
    source = replaceRequired(
      source,
      '  locationId?: string,\n'
        + '  displayUnitLocation?: boolean,\n',
      '  locationId?: string,\n'
        + '  unitDataOverride?: Record<string, any> | null,\n'
        + '  displayUnitLocation?: boolean,\n',
      'sidebar footer estimated-time unit data override prop type',
    );
    source = replaceRequired(
      source,
      '  locationId,\n'
        + '  openVisibleModal,\n',
      '  locationId,\n'
        + '  unitDataOverride,\n'
        + '  openVisibleModal,\n',
      'sidebar footer estimated-time unit data override prop',
    );
    source = replaceRequired(
      source,
      '            <ActionButtons\n'
        + '              openDiscardModal={openDiscardModal}\n'
        + '              handlePublishing={handlePublishing}\n'
        + '            />\n',
      '            <ActionButtons\n'
        + '              openDiscardModal={openDiscardModal}\n'
        + '              handlePublishing={handlePublishing}\n'
        + '              unitDataOverride={unitDataOverride}\n'
        + '            />\n',
      'sidebar footer estimated-time unit data override child prop',
    );
  }

  write(relativePath, source);
}

function patchActionButtonsStatusOverride() {
  const relativePath = 'src/course-unit/sidebar/components/sidebar-footer/ActionButtons.tsx';
  let source = read(relativePath);

  if (!source.includes('unitDataOverride')) {
    source = replaceRequired(
      source,
      '  openDiscardModal: () => void,\n'
        + '  handlePublishing: () => void,\n',
      '  openDiscardModal: () => void,\n'
        + '  handlePublishing: () => void,\n'
        + '  unitDataOverride?: Record<string, any> | null,\n',
      'action buttons estimated-time unit data override prop type',
    );
    source = replaceRequired(
      source,
      '  openDiscardModal,\n'
        + '  handlePublishing,\n'
        + '}: ActionButtonsProps) => {\n',
      '  openDiscardModal,\n'
        + '  handlePublishing,\n'
        + '  unitDataOverride,\n'
        + '}: ActionButtonsProps) => {\n',
      'action buttons estimated-time unit data override prop',
    );
    source = replaceRequired(
      source,
      '  const {\n'
        + '    id,\n'
        + '    published,\n'
        + '    hasChanges,\n'
        + '    enableCopyPasteUnits,\n'
        + '  } = useSelector(getCourseUnitData);\n',
      '  const selectedUnitData = useSelector(getCourseUnitData);\n'
        + '  const {\n'
        + '    id,\n'
        + '    published,\n'
        + '    hasChanges,\n'
        + '    enableCopyPasteUnits,\n'
        + '  } = unitDataOverride || selectedUnitData;\n',
      'action buttons estimated-time unit data override selector',
    );
  }

  write(relativePath, source);
}

removeOldHeaderTitleEstimate();
patchCourseUnit();
patchVideoSaveDurationSync();
patchCourseUnitDataThunks();
patchPublishControlsStatusRefresh();
patchSidebarHeaderStatusOverride();
patchSidebarBodyStatusOverride();
patchSidebarFooterStatusOverride();
patchActionButtonsStatusOverride();

console.log('estimated-time: authoring MFE patches applied');
