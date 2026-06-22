import React from 'react';
import PropTypes from 'prop-types';

export const CourseHomeOutlineEstimatedTimeWrapper = ({ component }) => (
  <>
    {component}
  </>
);

CourseHomeOutlineEstimatedTimeWrapper.propTypes = {
  component: PropTypes.node.isRequired,
};

export const CourseOutlineSidebarEstimatedTimeWrapper = ({ component }) => (
  <>
    {component}
  </>
);

CourseOutlineSidebarEstimatedTimeWrapper.propTypes = {
  component: PropTypes.node.isRequired,
};
