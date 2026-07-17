# Changelog

## 20.0.0

- Normalize the project against `cookiecutter-tutor-plugin` for Tutor 20/Teak.
- Rename the distribution to `tutor-contrib-estimatedtime` and the Python module
  to `tutorestimatedtime`; the Tutor plugin key remains `estimatedtime`.
- Preserve the existing Open edX APIs, XBlock fields, MFE package exports,
  video-duration synchronization, and authoring behavior.
- Require operators upgrading from `tutor-estimated-time` to uninstall the old
  distribution, install the renamed package, regenerate their Tutor environment,
  and rebuild the Open edX and MFE images.
