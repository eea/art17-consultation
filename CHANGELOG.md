Changelog
=========

5.0.1 - (2026-12-18)
--------------------
* Fix the ``flask user``, ``flask role`` and ``flask factsheet`` commands: none of them was registered (``@group.command`` without parentheses); their arguments are declared
* Fix ``flask user reset-password`` (``input().decode``), ``flask user deactivate`` output, ``flask factsheet genall`` (called the commands as functions)
* Fix ``flask dataset rm`` (raw SQL strings and MySQL quoting, never worked on PostgreSQL); it now asks for a confirmation (``--yes`` to skip)
* Fix the factsheet PDF generation writing bytes to a text file
* Fix adding an EtcDicSpeciesType in the admin (used ``self.session``, the ``db`` object since Flask-Admin 2)
* Fix "My details": choosing the stakeholder role removed all the user's roles, stakeholder too
* Fix the habitat summary for 2007-2012bis with a group selected (500: ``Dataset.objects``)
* Tests for the commands, the PDF renderer, the admin views and exports, the JSON endpoints, the config and details pages (coverage 82%)
* Upgrade SQLAlchemy 2.1, sentry-sdk 3, Flask-Security-Too 5.9.4, pandas 3.1.2, libpass 1.9.6, black 26.12.0. ``DB_SCHEMA=postgresql`` now means ``postgresql+psycopg2`` (SQLAlchemy 2.1 would use psycopg 3, which fails on text parameters compared with integer columns)
* Sentry: no user details, IP addresses, cookies or request bodies; passwords, tokens and their URL parameters filtered (``art17/sentry.py``)
* The image no longer contains ``docs/`` (46 MB) nor local ``sast/`` reports
* The image runs as uid/gid 10001 (was 1000): chown the static, maps and factsheets volumes to 10001 before deploying

5.0.0 - (2026-12-17)
---------------------
* New Docker image: DHI Python 3.15 multi-stage build, runs as uid 1000 with read-only code, gunicorn instead of uWSGI, ``/healthz`` endpoint and healthcheck, JS bundle built with the image
* ``COLLECT_STATIC=yes`` now copies the static files to ``STATIC_ROOT``
* Add Jenkins pipeline (flake8, tests with coverage, smoke test, SonarQube, Trivy) and dependabot; remove the GitHub tests workflow
* Split docker-compose into the base file and a local override
* Comments, conclusions and wiki: delete / decision / revision actions are POST only, permissions are checked on the server (comment must belong to the record, audit trail, revised flag, viewing comments)
* Assessors can no longer add conclusions, nor edit them during the consultation
* Deactivated users can no longer log in; changing a password or deactivating a user ends their sessions (migration 0074, makes ``active`` NOT NULL). All users are logged out once after the upgrade
* Accounts that are not EIONET accounts accept only their local password; new usernames may contain only letters, digits and ``. _ @ -``
* Logout is POST only
* Fix XSS in tooltips, AJAX content (sanitized with DOMPurify), chained selects and semicolon / envelope fields; remove ``|safe`` from the templates
* Add Content-Security-Policy with nonces, Permissions-Policy, ``Cache-Control: no-store`` on HTML pages, optional HSTS (``HSTS_SECONDS``); reject requests with NUL bytes
* Secure, HttpOnly, SameSite=Lax cookies; sessions expire after ``SESSION_LIFETIME_HOURS`` (default 12) of inactivity
* New settings ``PROXY_FIX_X_PROTO``, ``PREFERRED_URL_SCHEME``, ``MAX_CONTENT_LENGTH_MB``, ``ASSETS_AUTO_BUILD``; placeholder ``SECRET_KEY`` values are refused outside DEBUG
* ``EU_ASSESSMENT_MODE`` is no longer read from the environment (always off); ``AUTH_DEBUG`` removed
* ``AUTH_LOG_FILE`` defaults to stderr
* Sentry no longer sends personal data
* Admin: anonymization toggle is POST only, spreadsheet formulas are escaped in the exports, the file upload page is removed
* Remove the old Flash map viewer (the map images used by the factsheets stay)
* Factsheet queries use bound parameters
* Fix 2006 report groups and 2012bis comparisons (period compared as int and string)
* Editing a conclusion keeps its region; remove hidden form fields the server did not need
* Label the decision dropdowns for screen readers; password field without autocomplete
* Fix SonarQube bugs and code smells, refactor the most complex views, add tests
* Pin ``eea.usersdb`` by hash; upgrade nh3; move Sphinx / rst2pdf to ``requirements-docs.txt``
* Deployment: set ``PROXY_FIX_X_FOR=1``, use a ``SECRET_KEY`` of at least 32 characters, run migrations 0073 and 0074 (``MIGRATE=no`` in Helm), chown the static, maps and factsheets volumes to uid 1000
[dianaboiangiu]

4.2.0 - (2026-11-26)
---------------------
* Close local registration and new EIONET account creation outside the consultation period
* Fix EIONET users being able to log in with an old password after changing it in EIONET
* Escape the username in LDAP logins and reject empty passwords
* Hash local passwords with argon2; existing passwords keep working and are upgraded automatically at the user's next login
* Stop storing a local copy of EIONET users' passwords and remove the existing ones (migration 0073, also widens the password column)
* Limit login attempts (``LOGIN_RATE_LIMIT``, default ``10 per minute;50 per hour``) and registration / password recovery requests (``ACCOUNT_RATE_LIMIT``, default ``5 per minute;20 per hour``) per IP; new ``PROXY_FIX_X_FOR`` setting to use the real client IP behind the ingress
* Redirect the unused Flask-Security ``/login`` page to the art17 login
* Add a timeout to LDAP logins (``EEA_LDAP_TIMEOUT``, default 10s); local accounts can still log in when LDAP is down
[dianaboiangiu]

4.1.3 - (2026-11-13)
---------------------
* Show 0 instead of N/A in the habitat condition and species population mouseovers for 2019-2024
* Use code "gen" instead of "a" for genuine change in the reason for change mouseovers of the 2019-2024 EU assessments
[dianaboiangiu]

4.1.2 - (2026-11-10)
---------------------
* Fix admin and email password reset after the Flask-Security upgrade
* Fix mail server TLS/SSL and port settings
* Send password reset emails only for local accounts, with the same response for any address
* Add the user's name and username to the password reset email
* Add "Forgot your password?" links to the header and the login page
* Fix comments counter for anonymous users on the summary pages
[dianaboiangiu]

4.1.1 - (2026-11-10)
---------------------
* Fix csrf
[dianaboiangiu]

4.1.0 - (2026-11-09)
---------------------
* Zero values fix and add update note
* Upgrade packages
* Upgrade frontend packages
* Security fixes
* Update documentation
* Update README.rst
[dianaboiangiu]

4.0.13 - (2026-08-24)
---------------------
* Update packages
* Add sentry configuration
[dianaboiangiu]

4.0.12 - (2026-08-13)
---------------------
* Widen username columns from 25 to 50 characters
[olimpiurob]

4.0.11 - (2026-07-31)
---------------------
* Add disclaimer for zero values
[dianaboiangiu]

4.0.10 - (2026-07-27)
---------------------
* Update documentation
* Remove National Export role
* Rename ETC user role to Assessor
* Update consultation documents
* Add created by stakeholder filter on manual assessments export
[dianaboiangiu]

4.0.9 - (2026-06-11)
--------------------
* Upgrade packages
* Add autocomplete select
[dianaboiangiu]

4.0.8 - (2026-06-11)
--------------------
* Fix 0.0 validation error on assessments
[dianaboiangiu]

4.0.7 - (2026-05-27)
--------------------
* Add habitat map configuration for period 2024
* Use show assessment settings on user to hide current period assessemnts for selected users
  [dianaboiangiu]

4.0.6 - (2026-05-19)
--------------------
* Add manual asessments comments in Admin interface
  [dianaboiangiu]

4.0.5 - (2026-05-13)
--------------------
* Extend etc_dic_population_units fields length
  [dianaboiangiu]

4.0.4 - (2026-05-13)
--------------------
* Limit operator options for complementary favourable fields
  [dianaboiangiu]

4.0.3 - (2026-05-07)
--------------------
* Allow xlsx exports for Audit trails
  [dianaboiangiu]

4.0.2 - (2026-05-07)
--------------------
* Add audit trail export in Admin interface
  [dianaboiangiu]

4.0.1 - (2026-05-07)
--------------------
* Fix conclusion for Future prospects
  [dianaboiangiu]

4.0.0 - (2026-04-23)
--------------------
* Wrap up changes for new reporting period 2019-2024
  [dianaboiangiu]

3.5.2 - (2025-09-29)
--------------------
* Catch timeout on factsheets check
  [dianaboiangiu]

3.5.1 - (2025-03-13)
--------------------
* Prepare scripts for generating new reporting period
  [dianaboiangiu]

3.5.0 - (2024-02-03)
--------------------
* Upgrade packages to the latest versions
* Upgrade python to 3.13
  [dianaboiangiu]

3.4.12 - (2024-11-15)
---------------------
* Remove temporary species url fields
  [dianaboiangiu]

3.4.11 - (2024-11-15)
---------------------
* Remove temporary url fields
  [dianaboiangiu]

3.4.10 - (2024-11-13)
---------------------
* Corrent env name
  [dianaboiangiu]

3.4.9 - (2024-11-13)
--------------------
* Implement modifications for factsheets storage change
  [dianaboiangiu]

3.4.8 - (2024-09-02)
--------------------
* Set X-Frame-Options for Comments endpoints
  [dianaboiangiu]

3.4.7 - (2024-05-14)
--------------------
* Fix Dockerfile
* Fix 500 errors caused by query params
  [dianaboiangiu]

3.4.6 - (2023-03-08)
--------------------
* Fix 2001-2006 error
  [dianaboiangiu]

3.4.5 - (2023-02-10)
--------------------
* Sclerophilus scrub
  [dianaboiangiu]

3.4.4 - (2023-02-06)
--------------------
* Fix display of 2006 habitat report records
  [dianaboiangiu]

3.4.3 - (2022-09-08)
--------------------
* Fix email in footer
* Fix Dockerfile
  [dianaboiangiu]

3.4.2 - (2021-08-30)
--------------------
* Fix missing ldap package
* Fix missing display of marine habitats
  [dianaboiangiu]

3.4.1 - (2021-07-30)
--------------------
* Add legal text for personal information
  [dianaboiangiu]

3.4.0 - (2021-07-28)
--------------------
* Upgrade all packages
* Add black/flake8 formatting
* Switch from using Mysql to Postgres database
  [dianaboiangiu]

3.3.11 - (2021-03-09)
---------------------
* Change maps for period 2013-2018
  [dianaboiangiu]

3.3.10 - (2021-03-01)
---------------------
* Set new maps for period 2013-2018
  [dianaboiangiu]

3.3.9 - (2021-02-23)
--------------------
* Update 2013-2018 maps
  [dianaboiangiu]

3.3.8 - (2021-02-09)
--------------------
* Remove "Download factsheets"
  [dianaboiangiu]

3.3.7 - (2021-01-08)
--------------------
* Rearange migrations
  [dianaboiangiu]

3.3.6 - (2021-01-07)
--------------------
* Fix EU biogeographical assessments comment display
  [dianaboiangiu]

3.3.5 - (2020-12-07)
--------------------
* Allow edit datasheet for ETC/Admin users on period 2013
  [dianaboiangiu]

3.3.4 - (2020-11-02)
--------------------
* Remove default footnote when no subject is selected
  [dianaboiangiu]

3.3.3 - (2020-10-26)
--------------------
* Remove default footnote
  [dianaboiangiu]

3.3.2 - (2020-10-02)
--------------------
* Fix disclaimer text/set italic
  [dianaboiangiu]

3.3.1 - (2020-10-02)
--------------------
* Add 2013 disclaimer
* Update methodology document
  [dianaboiangiu]

3.3.0 - (2020-07-07)
--------------------
* Add methodology and step guide documents
  [dianaboiangiu]

3.2.15 - (2020-05-08)
--------------------
* Add available soon to the methodologies link
  [dianaboiangiu]

3.2.14 - (2020-05-04)
--------------------
* Fix datasheet view for unauthenticated users
  [dianaboiangiu]

3.2.13 - (2020-04-30)
--------------------
* Fix species text
  [dianaboiangiu]

3.2.12 - (2020-04-30)
--------------------
* Prepare text for webtool post-consultation phase
* Set assessment line rules for post consultation phase
  [dianaboiangiu]

3.2.11 - (2020-04-07)
--------------------
* Link occupied sufficiency methods to descriptions
  [dianaboiangiu]

3.2.10 - (2020-03-30)
--------------------
* Update the link to MS envelope
  [dianaboiangiu]

3.2.9 - (2020-03-27)
--------------------
* Fix method used description on mouse over
  [dianaboiangiu]

3.2.8 - (2020-03-27)
--------------------
* Allow reset to default for pre-filled fields
  [dianaboiangiu]

3.2.7 - (2020-03-06)
--------------------
* Allow ETC users to change MS in conclusions
  [dianaboiangiu]

3.2.6 - (2020-03-02)
--------------------
* Fix display for progress cell title
  [dianaboiangiu]

3.2.5 - (2020-02-19)
--------------------
* Allow only ETC/Admin users to see their assessment comments
* Nat/Stakeholders users can see their assessment comments and comment on them
  [dianaboiangiu]

3.2.4 - (2020-02-19)
--------------------
* Fix error for user with no role
  [dianaboiangiu]

3.2.3 - (2020-02-19)
--------------------
* Allow users to change between the role of stakeholder and national expert
* Allow etc users to edit other user's assessment backcasted value
  [dianaboiangiu]

3.2.2 - (2020-02-18)
--------------------
* Add helpdesk email on homepage
  [dianaboiangiu]

3.2.1 - (2020-02-17)
--------------------
* Add reset password option for local users
  [dianaboiangiu]

3.2.0 - (2020-02-14)
---------------------
* Add guidelines and privacy statements for consultation 2020
  [dianaboiangiu]

3.1.12 - (2020-02-14)
---------------------
* Hide comments for public in period 2018
  [dianaboiangiu]

3.1.11 - (2020-02-14)
--------------------
* Fix User registration password issue
* Change EU27 to EU28 on Homepage
  [dianaboiangiu]

3.1.10 - (2020-02-13)
--------------------
* Fix map disabled buttons
* Bring LDAP information on user first login
  [dianaboiangiu]

3.1.9 - (2020-02-11)
--------------------
* Fix site link in the e-mail notifications
  [dianaboiangiu]

3.1.8 - (2020-02-11)
--------------------
* Fix message for sensitive species map
* Fix password reset
* Add mail configuration 
  [dianaboiangiu]

3.1.7 - (2020-02-10)
--------------------
* Change maps settings for period 2018
* Fix reason for change acronym translation
  [dianaboiangiu]

3.1.6 - (2020-01-27)
--------------------
* Fix showing 2018 manual assessments
* Fix mouseover for population - best values
* Remove form submission on input keydown
  [dianaboiangiu]

3.1.5 - (2020-01-23)
--------------------
* Fix conclusion showing for older periods
  [dianaboiangiu]

3.1.4 - (2020-01-23)
--------------------
* Stop publishing EU lines before start date
  [dianaboiangiu]

3.1.3 - (2020-01-23)
--------------------
* Show correct empty value for Range on Automatic Assessments
* Update mouseover text for Target1
* Update Trend field dropdown
* Fix Unknown coloration for value N/A
* Add new abbreviations for manual form
  [dianaboiangiu]

3.1.2 - (2020-01-23)
--------------------
* Fix 500 error on report pages
* Fix annexes display for period 2018
  [dianaboiangiu]

3.1.1 - (2020-01-21)
--------------------
* Fix unicode error on progress page
* Change Forbidden error message on progress page
  [dianaboiangiu]

3.1.0 - (2019-12-04)
-------------------
* Fix security issues
  [dianaboiangiu]
  
3.0.9 - (2019-11-22)
--------------------
* Add maps urls for new period
  [dianaboiangiu]

3.0.8 - (2019-11-18)
--------------------
* Fix Greece original link
  [dianaboiangiu]

3.0.7 - (2019-11-15)
--------------------
* Set order for methods
* Display min, max, best values with 2 decimals
* Add newlines for MS value
  [dianaboiangiu]

3.0.6 - (2019-11-13)
--------------------
* Fix automatic species method
  [dianaboiangiu]

3.0.5 - (2019-11-13)
--------------------
* Add revision for datasheets
  [dianaboiangiu]

3.0.4 - (2019-11-11)
--------------------
* Add species lu new fields
  [dianaboiangiu]

3.0.3 - (2019-11-08)
--------------------
*  Fix Dockerfile wkhtmltopdf
  [dianaboiangiu]

3.0.2 - (2019-11-08)
--------------------
* Mody species text for period 2013
  [dianaboiangiu]

3.0.1 - (2019-11-07)
--------------------
* Mody text for period 2013
  [dianaboiangiu]

3.0.0 - (2019-11-07)
--------------------
* Release new period 2013-2018
  [dianaboiangiu]

2.11.5 - (2019-07-10)
--------------------
* Exposed Progress view now includes all groups
  [dianaboiangiu]

2.11.4 - (2019-07-09)
--------------------
* Use Eionet password reset link
  [dianaboiangiu]

2.11.3 - (2019-06-26)
-------------------
* Small fixes authentication
  [dianaboiangiu]

2.11.2 - (2019-06-26)
-------------------
* Set change password link
  [dianaboiangiu]

2.11.1 - (2019-06-21)
-------------------
* Remove eionet headers
* Move application authentication to Ldap server
  [dianaboiangiu]

2.11.0 - (2019-06-12)
-------------------
* Migrate header and footer to new Plone templates
  [dianaboiangiu]

2.10.9 - (2018-10-15)
-------------------
* Small fixes progress table view
  [dianaboiangiu]

2.10.8 - (2018-10-15)
-------------------
* Set new note for 2012bis period
* Add demo progress view
  [dianaboiangiu]

2.10.7 - (2018-09-12)
-------------------
* Add log message for static collecting in docker entrypoint
  [dianaboiangiu]

2.10.6 - (2018-09-12)
-------------------
* Simulate collect static for flask application
  [dianaboiangiu]

2.10.5 - (2018-09-11)
-------------------
* Set secure css link
  [dianaboiangiu]

2.10.4 - (2018-07-10)
-------------------
* Fix 2012bis manual assessment
  [dianaboiangiu]

2.10.3 - (2018-06-25)
-------------------
* Implement 2012bis feedback
  [dianaboiangiu]

2.10.2 - (2018-06-15)
-------------------
* Fix Dockerfile libmsqlclient package
  [dianaboiangiu]

2.10.1 - (2018-06-13)
-------------------
* Add cdr links to summary/report
  [dianaboiangiu]

2.10.0 - (2018-05-25)
-------------------
* Fixes for period 2012bis
  [dianaboiangiu]

2.9.9 - (2018-04-20)
-------------------
* Prepare 2012bis period
  [dianaboiangiu]

2.9.8 - (2018-03-20)
-------------------
* Fix travis settings file
  [dianaboiangiu]

2.9.7 - (2018-03-20)
-------------------
* Remove user permissions for staging tests
  [dianaboiangiu]

2.9.6 - (2018-03-20)
-------------------
* Add period dynamic filtering of countries on reports
* Add command for importing greece
  [dianaboiangiu]

2.9.5 - (2018-02-15)
-------------------
* Add README badges
* Fix summary for 2012bis period
  [dianaboiangiu]

2.9.4 - (2018-02-15)
-------------------
* Fix auto assessment button show
  [dianaboiangiu]

2.9.3 - (2018-02-14)
-------------------
* Prepare application for new period 2012bis
  [dianaboiangiu]

2.9.2 - (2018-01-30)
--------------------
* Fix docker error
  [nico4]

2.9.1 - (2018-01-30)
--------------------
* Switch to semantic versioning
* Follow redirects in Dockerfile
  [nico4]

2.9 - (2018-01-30)
------------------
* Fix docker install wkhtmltopdf
  [nico4]

2.8 - (2018-01-30)
------------------
* Fix factsheets remote urls
  [catalinjitea]

2.7 - (2017-06-09)
------------------
* Improve README for docker installation
  [iuliachiriac]

2.6 - (2017-05-10)
------------------
* Missing factsheets in dockerized article 17 si article 12
  [chiridra refs #84975]

2.5 - (2017-05-09)
------------------
* Dockerise Article 17 consultation tool
  - create also the binds database
  - cleanup
  [chiridra refs #81735]

2.4 - (2017-05-05)
------------------
* Dockerise Article 17 consultation tool
  - use SCRIPT_NAME env variable to correctly set the "Recover password" url
  [chiridra refs #81735]

2.3 - (2017-04-24)
------------------
* removed hardcoded values for mysql server [nituacor refs #81735]

2.2 - (2017-04-21)
------------------
* Dockerise Article 17 consultation tool
  - processed two more env variables needed for production deploy
  [chiridra refs #81735]

2.1 - (2017-04-20)
------------------
* article17 staging
  - running gunicorn with -e SCRIPT_NAME=$SCRIPT_NAME to set
  the prefix (default is /)
  [chiridra refs #83820]

2.0 - (2017-03-30)
-----------------------
* Dockerise Article 17 consultation tool
  - discarded waitress and supervisor and used gunicorn
  - loaded settings from environment
  - major changes to Docker file: added docker-entrypoint script for
    running the app
  - added docker compose files version 2 for production and devel
    environments
  - added CHANGELOG.md file for tracking changes and keeping versions
  [chiridra refs #81735]

1.0 - (2013-01-01)
------------------
* Initial release
