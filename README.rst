Estimated Time plugin for Tutor
===============================

Tutor plugin for Open edX Teak that adds estimated completion time metadata to
course content, renders it in ``frontend-app-learning``, and lets course
authors override unit estimates in ``frontend-app-authoring``.

Installation
------------

.. code-block:: bash

   pip install tutor-contrib-estimatedtime
   tutor plugins enable estimatedtime
   tutor config save
   tutor images build openedx mfe

If CMS still shows a traceback from ``cms_overrides.py`` that calls
``estimate_payload`` inside ``create_xblock_info``, the running Open edX image is
still using an old backend package. Rebuild the openedx image and verify the
installed package version from the CMS container:

.. code-block:: bash

   tutor images build openedx --no-cache
   tutor dev restart cms lms
   tutor dev exec cms python -c "import estimated_time_to_complete; print(estimated_time_to_complete.__version__)"

The expected version is ``20.0.0``.

Upgrading from the legacy package
---------------------------------

Version 20 adopts the naming and packaging conventions from
``cookiecutter-tutor-plugin``. The Tutor plugin key and configuration keys are
unchanged, but the Python distribution and import package have been renamed.

.. code-block:: bash

   pip uninstall tutor-estimated-time
   pip install tutor-contrib-estimatedtime
   tutor config save
   tutor images build openedx mfe

The old ``tutor_estimated_time`` import package is intentionally not retained.
Custom code importing the plugin module directly must use
``tutorestimatedtime``.

The plugin installs:

* ``estimated_time_to_complete``, an Open edX Django extension for LMS/CMS
  metadata, aggregation, and Studio override APIs.
* ``@openedx/estimated-time-to-complete``, a Paragon-based MFE package consumed
  by Teak plugin slots.

Configuration
-------------

Operators can tune defaults through Tutor config:

.. code-block:: bash

   tutor config save \
     --set ESTIMATEDTIME_DEFAULT_MINUTES=1 \
     --set ESTIMATEDTIME_HTML_WORDS_PER_MINUTE=265 \
     --set ESTIMATEDTIME_MAX_OVERRIDE_MINUTES=600 \
     --set ESTIMATEDTIME_OUTLINE_CACHE_TIMEOUT_SECONDS=300 \
     --set ESTIMATEDTIME_SHOW_TO_LEARNERS=true

For block-type defaults, set a mapping in ``config.yml``:

.. code-block:: yaml

   ESTIMATEDTIME_DEFAULT_MINUTES_BY_BLOCK_TYPE:
     html: 2
     problem: 3
     video: 5
     openassessment: 10
     drag-and-drop-v2: 5

These values are rendered into the Django setting
``ESTIMATED_TIME_TO_COMPLETE``. The frontend reads estimated-time metadata from
LMS/CMS APIs and does not hardcode component defaults.

``ESTIMATEDTIME_OUTLINE_CACHE_TIMEOUT_SECONDS`` controls the short-lived LMS
course estimate map cache used by the learning MFE. Set it to ``0`` to disable
that cache.

Authoring API
-------------

Studio exposes:

* ``GET /estimated-time/api/v1/units/<usage_key>/``
* ``PATCH /estimated-time/api/v1/units/<usage_key>/``

Patch body:

.. code-block:: json

   { "override_estimated_time_minutes": 12 }

Use ``null`` to clear an override:

.. code-block:: json

   { "override_estimated_time_minutes": null }

Overrides are only available to authenticated authors with Studio write access
to the course, and only for vertical/unit blocks.

Learning API
------------

The LMS exposes a cached course estimate map used by the learning MFE after the
standard outline has rendered:

* ``GET /estimated-time/api/v1/courses/<course_key>/outline/``

Video Duration Metadata
-----------------------

Video estimates prefer measured duration metadata when it is available. The
backend checks current video sources in this order:

* YouTube video IDs, using the platform YouTube API settings.
* Open edX VAL video IDs for CMS-uploaded videos.
* Direct HTML5/HLS/MP4 URLs, including normalized AWS or CloudFront sources.

The plugin stores the matched source key in ``estimated_time_video_url`` and the
measured duration in seconds in ``estimated_time_video_duration``. Direct video
source keys drop query strings and fragments so presigned URL tokens do not
cause repeated metadata churn. If the stored source no longer matches the
current video source, the backend falls back to configured defaults until a new
lookup succeeds.

Existing courses can be backfilled with the management command:

.. code-block:: bash

   tutor dev exec cms python manage.py refresh_estimated_time_video_durations --dry-run
   tutor dev exec cms python manage.py refresh_estimated_time_video_durations --course course-v1:ORG+COURSE+RUN --force

Use ``--dry-run`` to report changes without persisting metadata, ``--course`` to
limit the scan to one course key, and ``--force`` to retry lookups even when the
stored source already matches.

Frontend Integration
--------------------

The plugin registers a Teak plugin slot for the authoring sidebar editor:

* ``org.openedx.frontend.authoring.course_unit_sidebar.v2``

The learning MFE slot surfaces are coarse for exact unit label placement, so the
MFE image build runs a small idempotent source patch that preserves default
behavior while rendering estimate badges next to unit names and course aggregate
text under the course title.

In authoring, the sidebar editor is rendered as a Paragon ``Card`` in the unit
sidebar. The MFE image build also applies an idempotent source patch to display
the unit's current estimated time below the unit title on the unit page.

The source patches intentionally fail the image build when expected upstream MFE
markers disappear. That keeps Open edX upgrades from silently dropping estimated
time UI while still allowing repeated Tutor builds to re-run the same patches
without duplicating imports or rendered components.

Development
-----------

Install the development dependencies and run the cookiecutter-style validation
targets:

.. code-block:: bash

   pip install -e ".[dev]"
   make test

The backend and frontend build trees are rendered into separate Docker contexts.
This is the only intentional structural deviation from the base cookiecutter:
the plugin extends the existing Open edX and MFE images rather than defining a
standalone image.

License
-------

This software is licensed under the GNU Affero General Public License v3 or
later. See ``LICENSE.txt``.
