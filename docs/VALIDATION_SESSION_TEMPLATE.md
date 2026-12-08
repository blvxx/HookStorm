# HookStorm — Independent Validation Session Record

Use one copy of this template per independent tester. Keep records anonymized. Do not collect names,
email addresses, employer names, customer names, account IDs, webhook payloads, endpoint URLs,
credentials, source code, production logs, or other confidential information.

**Purpose:** record observable use and blockers for Gate 1. This is not a customer testimonial,
sales record, benchmark, or proof of willingness to pay.

## 1. Session metadata

~~~text
Anonymous tester ID: T01
Date (UTC):
Session mode: async / call / paired session
Consent to record anonymized product feedback: yes / no
Permission to quote or attribute publicly: no / yes (record exact scope separately)
Independent of HookStorm project: yes / no
Role category: backend engineer / platform / QA / other
Stack category: Python / other (do not list employer or private systems)
Webhook ownership: owns receiver / contributes / does not own
Webhook event category: payments / orders / subscriptions / other (generic category only)
Environment: local / isolated staging
Synthetic data only: yes / no
~~~

Stop the session if the tester does not consent to anonymized notes. Public attribution requires
separate explicit permission; consent to feedback collection does not imply testimonial permission.

## 2. Current workflow and pain

Record the tester's words accurately, but remove identifying details.

~~~text
Webhook behavior they currently test:
How they test retries today:
How they detect duplicate processing:
How they verify idempotency/business state:
Current workaround or tool:
How often the problem occurs: unknown / weekly / monthly / per release / other
Consequence of failure:
Evidence this is a current problem (not hypothetical):
~~~

Do not lead with HookStorm's feature list. Ask about their existing process first.

## 3. Hands-on run

~~~text
Installed from source successfully: yes / no
Python version:
OS category: Windows / macOS / Linux
Local demo started successfully: yes / no
Scenario validation passed: yes / no
Run completed: yes / no
Report opened and understood: yes / no
Receiver saw duplicate delivery: yes / no
Final processed_events value:
Expected result observed: yes / no / unclear
Time to first completed run (minutes; approximate):
Exact step where they got stuck:
Error category / sanitized message (no paths, tokens or private URLs):
~~~

For the canonical local demo, use [demo-walkthrough.md](demo-walkthrough.md). The expected fixture
result is two deliveries with one committed business effect (processed_events: 1). This proves
only the included sample receiver's behavior, not an application's universal exactly-once guarantee.

## 4. Application-level validation

Complete this section only when the tester chooses to adapt HookStorm to an endpoint they own or
are explicitly authorized to test.

~~~text
Tester chose to proceed: yes / no
Receiver owned/authorized by tester: yes / no
Environment confirmed non-production: yes / no
Synthetic records and credentials used: yes / no
Scenario adapted by tester: yes / no
Read-only business-state assertion used: yes / no
Existing test gap identified: yes / no / inconclusive
What behavior was observed (sanitized, no payloads or customer data):
Did HookStorm reveal a gap or confirm an existing control:
~~~

Never ask a tester to provide endpoint URLs, credentials, payloads, production logs, screenshots
containing secrets, or customer data. Do not run any test against an endpoint without the owner's
explicit authorization and an isolated non-production setup.

## 5. Friction and product signal

~~~text
Most confusing step:
Missing capability or defect:
Feature requested (tester wording):
Would repeat this test: yes / no / uncertain
Would add it to CI: yes / no / uncertain
Concrete reason for that answer:
What would have to change before adoption:
Next action agreed (if any):
Did the tester complete a second run later: yes / no / not yet
Did the tester add the test to CI: yes / no / not yet
~~~

A feature request is not automatically a buying signal. Record the observed behavior and the
specific continuation action separately from opinions.

## 6. Outcome classification

Choose one outcome based on observed evidence:

- **Completed / continuation signal:** independent install and local run completed, plus a repeat
  run, CI adoption, or a concrete adoption blocker the tester asks to resolve.
- **Useful but not adopted:** a real gap or useful confirmation was observed, but there is no
  repeat-use or CI signal yet.
- **Onboarding failure:** the tester could not complete the first local workflow.
- **No relevant pain:** their current workflow already addresses the problem or they do not own
  the receiver.
- **Inconclusive:** insufficient evidence or the session did not reach a meaningful test.

~~~text
Outcome:
Evidence supporting outcome:
What should change in product scope:
What should not be built based on this one session:
Follow-up date agreed by tester (if any):
~~~

## 7. Gate 1 evidence ledger

Maintain an aggregate ledger without personal identifiers. Do not mark a target achieved until
the corresponding underlying anonymized session record is complete.

| Signal | Target | Current count | Evidence reference |
|---|---:|---:|---|
| Relevant, personalized invitations sent | 15 | 0 | |
| Substantive conversations completed | 5 | 0 | |
| Independent local installs and demos completed | 3 | 0 | |
| Application-level validation on an isolated receiver | 1+ | 0 | |
| Strong continuation signal (repeat run, CI adoption, or concrete blocker) | 1+ | 0 | |

Keep declined, incomplete and failed sessions in the count history; do not silently discard them.
Do not count repository stars, impressions, downloads, compliments, internal team runs, or
hypothetical "I would use it" responses as hands-on validation.

## 8. Decision checkpoint

After the two-week experiment, record one:

- **Continue focused development:** multiple independent hands-on runs, application-level evidence,
  and at least one credible continuation signal.
- **Narrow the product:** a specific workflow is repeatedly valuable, but broader feature scope is
  not used.
- **Pause commercial feature expansion:** relevant people do not complete hands-on or
  application-level tests.
- **Extend the experiment:** only when there is a specific, time-bounded reason and a clear next
  evidence action.

~~~text
Decision:
Evidence summary:
Contradictory evidence / failed sessions:
Remaining uncertainty:
Next action:
Decision date:
~~~

Do not set a price, announce a paid tier, or start hosted Pro work from this Gate 1 record alone.
Gate 2 paid-value validation remains a separate step, and hosted implementation still requires
Gate 0 plus the applicable Gate 3 security/operations approval.
