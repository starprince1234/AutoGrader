/**
 * AUTO-GENERATED FROM openapi/b4.yaml — DO NOT EDIT BY HAND.
 *
 * Regenerate with: pnpm api:generate
 * Source of truth: MAIN/contracts/** (see docs/adr/ADR-0002-contract-generated-api-client.md).
 * Any hand edit is reported as contract drift by `pnpm api:check`.
 */

export interface paths {
    "/api/v1/auth/session": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Authenticate and open a session
         * @description Verifies credentials, returns a short-lived Ed25519 access token, and sets the
         *     refresh credential as an HttpOnly + Secure + SameSite cookie. The refresh
         *     credential is never returned in the response body. Failures do not reveal
         *     whether the principal exists.
         */
        post: operations["createSession"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/session/refresh": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Rotate the refresh credential and issue a new access token */
        post: operations["refreshSession"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/session/logout": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Invalidate the current session */
        delete: operations["deleteSession"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/jwks": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Publish the Ed25519 public keys
         * @description Every module verifies tokens locally against this key set instead of calling
         *     B4 on the request path. Keys are identified by `kid` and rotated from the
         *     runbook procedure.
         */
        get: operations["getJwks"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/registrations/code": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Send the e-mail verification code for a self-service registration
         * @description Self-service registration is open (no approval step): the caller proves the
         *     mailbox, the identity is checked against the administrator's allowlist, and the
         *     account created by `createRegistration` can sign in immediately.
         *
         *     This operation validates the claimed identity (13-digit student number, full
         *     name present in the allowlist) **before** sending anything, so a code is never
         *     mailed for an identity that cannot register. It stores only a SHA-256 digest of
         *     the code, bound to the exact registration intent, and it never stores the
         *     password. A missing or failing SMTP configuration is `503`: the endpoint never
         *     degrades to skipping verification.
         */
        post: operations["requestRegistrationCode"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/registrations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Complete a self-service registration with the e-mailed code
         * @description Verifies the code against the intent stored by `requestRegistrationCode`, then
         *     creates the account in one transaction: `b4.users`, `b4.credentials` (Argon2id),
         *     the platform `student` role, and a link for every roster enrollment that already
         *     carries this student number but no user yet. The account is usable immediately —
         *     there is no approval state.
         *
         *     The request repeats the e-mail only as a lookup key; the username, student number
         *     and display name come from the stored intent so that "what was verified" and
         *     "what is created" cannot diverge.
         */
        post: operations["createRegistration"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/password-reset/code": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Send the e-mail verification code for a password reset
         * @description Starts a password reset for the account carrying this registered e-mail address.
         *     The answer is deliberately identical for every syntactically valid address, whether
         *     or not an active account exists, so this endpoint cannot be used to enumerate
         *     accounts: a code is mailed only when the address belongs to an active account.
         *     It stores only a SHA-256 digest bound to the reset intent and never stores the
         *     plaintext code.
         *
         *     The TTL, resend window and hourly limits are the same mail-channel limits used by
         *     `requestRegistrationCode`. A missing or failing SMTP configuration is `503`, and
         *     no code is persisted in that case.
         */
        post: operations["requestPasswordResetCode"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/password-reset": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Replace the password using the e-mailed reset code
         * @description Consumes the code issued by `requestPasswordResetCode` exactly once, replaces the
         *     Argon2id credential, and revokes every refresh session of the account. Access
         *     tokens already issued remain valid only until their short TTL; the next refresh
         *     fails and the browser must sign in again with the new password.
         *
         *     Every code rejection (unknown address, missing/expired code, wrong code, attempts
         *     exhausted) uses the same `422` detail, for the same anti-enumeration reason as the
         *     code request. The plaintext password and code never enter a log line or an audit
         *     record.
         */
        post: operations["completePasswordReset"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/registration-allowlists/batches": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List every imported allowlist (one per class)
         * @description Each uploaded file is a **class**; the class name is the file name. Listing them is what
         *     lets an administrator keep several cohorts on the platform at once instead of replacing
         *     one snapshot with another.
         */
        get: operations["listRegistrationAllowlistBatches"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/registration-allowlists/batches/{batch_id}/entries": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                batch_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        /** Students of one class, ordered by student number */
        get: operations["listRegistrationAllowlistEntries"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/registration-allowlists/batches/{batch_id}": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                batch_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Delete a whole class (its students lose the right to register)
         * @description Deleting a class must not silently keep its students registrable: the entries are removed
         *     with the batch, so a student who is no longer in any class can no longer self-register.
         *     Accounts already created are unaffected -- they are users, not allowlist rows.
         */
        delete: operations["deleteRegistrationAllowlistBatch"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/registration-allowlists/entries/{entry_id}": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                entry_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Remove one student from a class */
        delete: operations["deleteRegistrationAllowlistEntry"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/registration-allowlists": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Report the active registration allowlist (admin only) */
        get: operations["getRegistrationAllowlist"];
        put?: never;
        /**
         * Add or replace a class registration allowlist from CSV, XLSX, XLS, or PDF (admin only)
         * @description The uploaded roster file (CSV, XLSX, XLS, or text-based PDF) carries the identity
         *     anchor used by self-service registration: a `姓名`/`学号` header (a `name`/
         *     `student_number` header is accepted too, including with leading course metadata rows
         *     and multi-page PDF headers/footers) and one row per student. Uploading for the
         *     same class name (`filename` without extension) **replaces** that class's allowlist
         *     in one transaction: rows absent from the new file can no longer register, and previous
         *     batches stay recorded for traceability.
         *
         *     Binary formats (XLSX/XLS/PDF) are detected by magic bytes and extension, and CSV
         *     supports UTF-8 (with or without BOM) or GBK/GB18030. A file containing anything
         *     other than 13-digit student numbers is rejected rather than imported partially.
         *     Columns are located by header name, never by position.
         */
        post: operations["addRegistrationAllowlistBatch"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/internal/identities/by-email": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Resolve a registered e-mail address to its account (internal)
         * @description Purpose: the mail intake (B2) receives a message whose sender is an e-mail address, and
         *     must turn that address into the account that submitted the work. B4 owns the address,
         *     so the lookup lives here rather than duplicating a copy of the user table in B2.
         *
         *     Why an internal endpoint rather than a wider teacher-facing one: this answers "which
         *     account has this address" for **any** address on the platform, which is exactly the
         *     question an enumeration attack wants. It therefore requires the pre-shared service
         *     credential and is never reachable with a user session.
         *
         *     The response deliberately omits the address itself: the caller already knows the
         *     address it asked about, and echoing it back would put a second copy of personal data
         *     into B2's database for no functional gain.
         *
         *     Not found is `404`, not an empty object: the intake turns that into a quarantine record
         *     ("sender does not match any account"), which is a decision it can only make if "no such
         *     account" is distinguishable from "malformed request".
         */
        get: operations["lookupIdentityByEmail"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/internal/users/{user_id}/authorization": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        /**
         * Current effective roles and course membership of one account (internal)
         * @description Purpose (v0.32.0): the assignment, submission and grade APIs must decide access from
         *     the caller's **current** effective membership, but the authoritative facts (roles,
         *     active course enrollment, section, class) belong to B4. A JWT `scope` claim is only a
         *     snapshot taken when the token was issued: a student added to a course after sign-in
         *     would be invisible to the token, and a student removed from a course would keep access
         *     until the token expires. B3 and B2 therefore ask this endpoint at request time instead
         *     of trusting the token's scope.
         *
         *     Returns identifiers only -- no name, e-mail address or student number. Being internal
         *     is not authorization: the caller must present the pre-shared `serviceToken`.
         */
        get: operations["getInternalUserAuthorization"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/internal/courses/{course_id}": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        /**
         * Authoritative course code and title for one course (internal)
         * @description B3 uses this internal endpoint on question creation, revision and publication to fetch
         *     the authoritative `course_code` for the course-language-io_type matrix check.
         */
        get: operations["getInternalCourse"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/internal/course-targets/validate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Confirm that an assignment target belongs to one course (internal)
         * @description B3 owns assignments and stores an assignment's **target** (target sections and named
         *     students), but it does not own the roster: `b4.sections` and `b4.enrollments` are B4's
         *     facts. So "do these ids actually belong to this course" is asked here, **before** the
         *     assignment row is written, and a target that cannot be confirmed is refused with `422`
         *     instead of being stored and silently widened.
         *
         *     Three properties are deliberate:
         *
         *     1. **A target is a filter, not a snapshot.** Sections are checked against the course
         *        they belong to, students against an *active enrollment* in that course. Nothing is
         *        copied by this call and nothing is frozen, so a student who leaves later stops
         *        matching -- exactly how the course-level audience behaved before the target existed.
         *     2. **The refusal names what was wrong.** The `422`'s `detail` lists the offending ids.
         *        They came from the caller, so echoing them leaks nothing, and a client that silently
         *        dropped them would hide a picker bug behind a successful write.
         *     3. **Empty means the whole course, and is not an error.** A body naming neither a
         *        section nor a student is valid and is echoed back unchanged: "no narrowing" is a real
         *        target (it is the shape of every assignment created before the field existed).
         *
         *     `404` means the course itself does not exist -- a different statement from "the course
         *     exists and these ids are not part of it". The response echoes the confirmed ids in a
         *     stable order so the caller writes down exactly what was checked.
         */
        post: operations["validateCourseTargets"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/internal/assignment-notifications": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Materialise the publication notification of one assignment (internal)
         * @description Called by B3 once an assignment is published; the B3 side retries because a transient
         *     failure must not lose the notification. The call is **idempotent by `assignment_id`**:
         *     a repeat returns the already materialised summary and never duplicates recipients or
         *     sends anything twice. Delivery itself is performed by the B4 notification sender
         *     (`python -m autograder_b4.ops.notifications`), which is why this endpoint only records
         *     what must be sent and every recipient's status.
         *
         *     The audience is the course's current active roster **narrowed by the assignment's
         *     target** (v0.38.0), which is the same set the submission path admits. Unregistered
         *     students, students whose account has no e-mail address, and deactivated accounts are
         *     recorded with distinct skipped statuses and reason codes; "no notification" is
         *     therefore never reported as "delivered".
         */
        post: operations["createAssignmentNotifications"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{course_id}/assignments/{assignment_id}/notifications": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: components["schemas"]["Uuid"];
                assignment_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        /**
         * Delivery status of one assignment notification (staff)
         * @description Staff-only (write access to the course). Returns the campaign summary plus one row per
         *     intended recipient, including the students that could not be notified and why. The
         *     delivery list is a cursor page so a large course is never presented as a partial list.
         *     `404` means B4 has no notification for this assignment id; it does not say whether the
         *     assignment exists -- assignments are owned by B3 and are not checked here.
         */
        get: operations["getAssignmentNotifications"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{course_id}/assignments/{assignment_id}/notifications/retry": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: components["schemas"]["Uuid"];
                assignment_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Re-arm failed deliveries of one assignment notification (staff)
         * @description Only rows in `failed` are reset to `pending` (attempts cleared, `next_attempt_at` set
         *     to now); the sender will try them again on its next pass. Rows skipped because the
         *     student has no account, no address or an inactive account are **not** retried: sending
         *     again cannot fix those reasons, and pretending otherwise would hide them. Returns the
         *     updated summary.
         */
        post: operations["retryAssignmentNotifications"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{course_id}/assignments/{assignment_id}/notifications/remind": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: components["schemas"]["Uuid"];
                assignment_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Remind the students who have not submitted yet (staff)
         * @description Staff-only (write access to the course). Creates one **reminder campaign** for the
         *     given enrollments and returns its summary; delivery is the same resumable sender pass
         *     that delivers the publication notification, so `sent` is still only written after the
         *     SMTP server accepted the message.
         *
         *     The reminder text has two parts and only the second is a caller input:
         *     * a **server-composed prompt** naming the course, the assignment and the due time
         *       ("please finish it in the platform"). It is generated here, so a client cannot
         *       remove or rewrite it -- that is what "自动包括提示语" means;
         *     * an optional `note` from the teacher, appended after the prompt.
         *
         *     Reminders are separate from the publication notification on purpose: a campaign is a
         *     record of "I told this audience at this moment", and its per-recipient delivery rows
         *     are the evidence. Repeating the call creates a new campaign (a second reminder), which
         *     is why recipient counts must be read per campaign rather than assumed idempotent.
         *
         *     `enrollment_ids` outside the course's current active roster are **refused with 422**
         *     rather than silently dropped: sending to an unknown id would notify the wrong person,
         *     and silently ignoring it would let a stale UI believe the reminder reached everyone.
         *     Rows that cannot be reached (no account, no address, inactive account) are recorded as
         *     skipped with a reason, exactly like the publication notification.
         */
        post: operations["remindAssignmentStudents"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/me": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Read the caller's own account facts
         * @description Returns the caller's own row only: no e-mail address and no other user's data. Since
         *     v0.32.0 it also carries `memberships` (the caller's active course/section/class
         *     enrollments), which is the only way a student can be shown "which courses, which
         *     课序 and which 班级 am I in" without a staff-only roster endpoint.
         *     Every authenticated caller may read only themselves.
         */
        get: operations["getCurrentUser"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/users": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List platform users (admin only) */
        get: operations["listUsers"];
        put?: never;
        /** Create a platform user (admin only) */
        post: operations["createUser"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/users/{user_id}": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Deactivate a user (admin only)
         * @description **Deactivation, not deletion.** The row, its historical records and the accounts it
         *     owns stay in place; `is_active` becomes `false` and every open session of that user is
         *     revoked, so the account can no longer sign in. An administrator whose own row this is
         *     gets `409`: deactivating yourself would end the session that is performing the request
         *     and can leave the platform without an active administrator. The opposite direction is
         *     `activateUser`; this verb never revives an account by itself.
         */
        delete: operations["deleteUser"];
        options?: never;
        head?: never;
        /** Update a user or reassign roles (admin only) */
        patch: operations["updateUser"];
        trace?: never;
    };
    "/api/v1/users/{user_id}/activate": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Re-activate a deactivated user (admin only)
         * @description **Soft re-activation, the inverse of `deleteUser`.** `is_active` becomes `true`, the
         *     deactivation timestamp is cleared and the account may sign in again; the row, its
         *     historical records and every course membership stay untouched, so reviving an account
         *     never rewrites history or re-creates enrollments. `updated_at` advances, which is what
         *     a concurrent editor compares against.
         *
         *     The self-service rule is symmetric with `deleteUser`: an administrator whose own row
         *     this is gets `409`. State changes on the account performing the request are refused in
         *     both directions, so no single administrator can lock or unlock themselves.
         */
        post: operations["activateUser"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List courses within the caller's authorization scope */
        get: operations["listCourses"];
        put?: never;
        /** Create a course (teacher or admin) */
        post: operations["createCourse"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{course_id}": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Retire a course (soft delete)
         * @description The row is kept and marked inactive: submissions, grades and audit records refer to the
         *     course by id, so removing it outright would leave history pointing at nothing. The course
         *     disappears from `listCourses`, which is what "deleted" means for the teacher.
         */
        delete: operations["deleteCourse"];
        options?: never;
        head?: never;
        /**
         * Rename a course (teacher of that course, or admin)
         * @description Only the title is writable. The course code is an identity: rosters, assignments and
         *     exports match on it, so renaming it in place would silently break references rather than
         *     rename a course. A wrong code is fixed by creating the right course, not by editing this
         *     one.
         *
         *     `expected_updated_at` is an optimistic lock. Two teachers renaming the same course at the
         *     same time must not have one edit vanish; the stale writer gets `409` and re-reads.
         */
        patch: operations["updateCourse"];
        trace?: never;
    };
    "/api/v1/courses/{course_id}/sections": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        /** List sections (课序) of a course */
        get: operations["listSections"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{course_id}/sections/{section_id}": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: components["schemas"]["Uuid"];
                section_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Create a section (teacher or admin) */
        post: operations["createSection"];
        /**
         * Delete a section together with its classes and roster rows
         * @description A `stop` section groups classes (班级); deleting it removes its classes and their
         *     roster rows. Assignments are course-scoped since v0.32.0, so no assignment target
         *     references a section any more -- there is nothing left to dangle.
         */
        delete: operations["deleteSection"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/sections/{section_id}/classes": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                section_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        /** List the classes (班级) of one section */
        get: operations["listClasses"];
        put?: never;
        /**
         * Create one class inside an existing section
         * @description A section (课序) contains one or more classes (班级); creating a class never creates a
         *     section. Several classes that were already registered (registration allowlist batches)
         *     can therefore be attached to the **same** existing section.
         *
         *     When `batch_id` is present the class starts with that registered class's students,
         *     copied as unbound roster rows; an account that already exists for a student number is
         *     linked immediately. Re-attaching the same batch to the same section returns the
         *     existing class (idempotent) instead of duplicating rows.
         *
         *     The request is refused with `409` when any of those students is already actively
         *     enrolled in this course in a different section/class: one student may belong to at
         *     most one active section per course, and the server never picks one silently. The
         *     whole request rolls back; nothing half-written remains.
         */
        post: operations["createClass"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/classes/{class_id}": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                class_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Delete one class together with its roster rows */
        delete: operations["deleteClass"];
        options?: never;
        head?: never;
        /** Rename one class */
        patch: operations["renameClass"];
        trace?: never;
    };
    "/api/v1/classes/{class_id}/enrollments": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                class_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        /** List the roster of one class */
        get: operations["listClassEnrollments"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{course_id}/enrollments": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        /**
         * Page through the complete roster of a course
         * @description The teacher's course-wide roster: every active enrollment of every section and class,
         *     including students without an account (`student_id` null) and their class/section.
         *     This is the read a teacher detail page must page through completely; deriving the
         *     roster from one class or one section would present a partial list as the audience.
         */
        get: operations["listCourseEnrollments"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/courses/{course_id}/roster-summary": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        /**
         * Server-computed audience counts for one course
         * @description Counts are computed in SQL over the whole course, not summed from a client page: a
         *     teacher's "how many students are in this course" answer must not depend on how many
         *     pages the browser happened to load.
         */
        get: operations["getCourseRosterSummary"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/sections/{section_id}/enrollments": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                section_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        /**
         * List the roster of a section
         * @description Returns student identity fields only to callers authorized for the section.
         */
        get: operations["listEnrollments"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/enrollments/{enrollment_id}": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                enrollment_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Remove a roster entry */
        delete: operations["deleteEnrollment"];
        options?: never;
        head?: never;
        /**
         * Edit a roster entry (RQ-B-1-20)
         * @description Requires write permission for the section. Concurrency is guarded by
         *     expected_updated_at; a mismatch returns 409 instead of overwriting. Every
         *     successful edit writes an audit record with the actor, target and a digest
         *     of the before/after values.
         */
        patch: operations["updateEnrollment"];
        trace?: never;
    };
    "/api/v1/roster-imports": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Upload a roster file and start parsing (RQ-B-1-10)
         * @description Accepts a CSV, XLSX, XLS (BIFF), or text-based PDF roster for one **class**: the caller
         *     names the course, the section (课序) and the class (班级) the file belongs to, and the
         *     server verifies that the class belongs to that section and the section to that course.
         *     The parser locates the first header row containing both student-number and display-name
         *     aliases within the leading rows, extracts any leading course metadata for verification,
         *     and never guesses ambiguous columns (`mapping_required`). No roster row is persisted
         *     before confirmation.
         */
        post: operations["createRosterImport"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/roster-imports/{roster_import_id}": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                roster_import_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        /** Read the parse preview and per-row validation result */
        get: operations["getRosterImport"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/roster-imports/{roster_import_id}/mapping": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                roster_import_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        get?: never;
        /**
         * Confirm or correct the column mapping
         * @description Required when the import is in `mapping_required`; the mapping is recorded for traceability.
         */
        put: operations["setRosterColumnMapping"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/roster-imports/{roster_import_id}/confirm": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                roster_import_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Commit the previewed roster atomically (RQ-B-1-10)
         * @description Idempotent: repeating the confirmation does not duplicate rows. Atomic: either
         *     every accepted row is written or none is. Rejected with 422 when
         *     `course_verification.status` is `mismatched`. Emits
         *     `autograder.v1.roster.import.completed` on success; the payload carries no PII.
         */
        post: operations["confirmRosterImport"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/audit-records": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Query audit records (admin or authorized teacher) */
        get: operations["listAuditRecords"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/modules": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Runtime module registry (RQ-B-4-40)
         * @description Reports the modules the composition host actually loaded, so "plug and play"
         *     is observable at runtime rather than asserted in prose. The registry content
         *     must agree with each module's module.yaml and SDK descriptor; a disagreement
         *     is reported as a failure, never smoothed over.
         */
        get: operations["listRegisteredModules"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/modules/{module}/health": {
        parameters: {
            query?: never;
            header?: never;
            path: {
                module: string;
            };
            cookie?: never;
        };
        /** Per-module health reported through the host */
        get: operations["getModuleHealth"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /**
         * @description The minimum B2 needs to attach a submission to its owner: a stable id, the student
         *     number for cross-checking the attachment name, and the display name for the review
         *     list. No e-mail address is returned (see `lookupIdentityByEmail`).
         */
        InternalIdentity: {
            user_id: components["schemas"]["Uuid"];
            username: string;
            display_name: string;
            student_number?: string | null;
            roles: components["schemas"]["Role"][];
            is_active: boolean;
        };
        /**
         * @description One class (班级) inside a section (课序). A class is deliberately not a section: a
         *     section contains one or more classes, and a course can therefore have several student
         *     groups in the same 课序 (v0.32.0). `enrollment_count`/`bound_count` are computed over
         *     the class's active roster rows; `bound_count` is the subset linked to an account.
         */
        ClassPublic: {
            class_id: components["schemas"]["Uuid"];
            course_id: components["schemas"]["Uuid"];
            section_id: components["schemas"]["Uuid"];
            class_name: string;
            /**
             * @description Where the class came from: a registered class (allowlist batch), an uploaded roster file, or manual creation.
             * @enum {string}
             */
            source: "registered_class" | "roster_import" | "manual";
            /** @description The registration allowlist batch this class was attached from; null for uploaded/manual classes. */
            allowlist_batch_id?: components["schemas"]["Uuid"] | null;
            enrollment_count: number;
            bound_count: number;
            created_at?: components["schemas"]["Timestamp"];
        };
        /**
         * @description Create one class inside an existing section. With `batch_id`, the class starts as a
         *     copy of that registered class's roster (accounts already existing for a student number
         *     are linked immediately); without it the class starts empty. `class_name` defaults to
         *     the registered class name (file name without extension) when a batch is given.
         */
        ClassCreate: {
            class_name: string;
            batch_id?: components["schemas"]["Uuid"] | null;
        };
        ClassRename: {
            class_name: string;
        };
        /**
         * @description Server-computed audience counts for one course (v0.32.0). Every number is aggregated
         *     in SQL over all active enrollments; none of it is summed from a client page, so a
         *     teacher's "how big is this audience" answer cannot silently depend on pagination.
         */
        RosterSummary: {
            course_id: components["schemas"]["Uuid"];
            section_count: number;
            class_count: number;
            student_total: number;
            bound_count: number;
            unbound_count: number;
            sections: {
                section_id: components["schemas"]["Uuid"];
                section_code: string;
                term: string | null;
                class_count: number;
                student_total: number;
                bound_count: number;
                unbound_count: number;
                classes: {
                    class_id: components["schemas"]["Uuid"];
                    class_name: string;
                    student_total: number;
                    bound_count: number;
                    unbound_count: number;
                }[];
            }[];
        };
        /**
         * @description One active course enrollment of the caller, with the section and class they belong to.
         *     This is what lets a student see "which course, which 课序, which 班级 am I in" and
         *     switch between several courses; it contains no other student's data.
         */
        MyMembership: {
            course_id: components["schemas"]["Uuid"];
            course_code?: string | null;
            course_title: string;
            section_id: components["schemas"]["Uuid"];
            section_code: string;
            term?: string | null;
            class_id: components["schemas"]["Uuid"];
            class_name: string;
        };
        /**
         * @description Authoritative access facts for one account, read by B3/B2 on every request that decides
         *     assignment/submission/grade access. Ids only: a name, e-mail address or student number
         *     must never travel through this internal channel.
         */
        InternalUserAuthorization: {
            user_id: components["schemas"]["Uuid"];
            platform_roles: components["schemas"]["Role"][];
            /** @description Course ids this account is staff (teacher) on. */
            course_grants: components["schemas"]["Uuid"][];
            /** @description Active student enrollments: the courses this account may see and submit in, and where. */
            enrollments: {
                course_id: components["schemas"]["Uuid"];
                section_id: components["schemas"]["Uuid"];
                class_id: components["schemas"]["Uuid"];
            }[];
        };
        /** @description Authoritative course metadata for internal service-to-service validation. */
        InternalCourse: {
            course_id: components["schemas"]["Uuid"];
            course_code?: string | null;
            title: string;
        };
        /**
         * @description What B3 hands to B4 when an assignment is published. B4 narrows the course's current
         *     active roster by the assignment's **target** and snapshots the result into recipients;
         *     the assignment facts are copied only for the message body (B4 does not own assignments
         *     and cannot read B3's schema).
         *
         *     The target travels as data rather than as a resolved student list because B3 does not
         *     hold the roster: resolving it there would need a second roster copy, and that copy
         *     would be the one that drifts. Narrowing here applies the same filter the submission
         *     admission path applies, so "who was told" and "who may submit" cannot come out as two
         *     different sets.
         *
         *     An id that no current roster row matches is simply not a recipient: B3 has the target
         *     confirmed by `validateCourseTargets` before publishing, so a second refusal in a
         *     different vocabulary at delivery time would turn one mistake into two failures.
         */
        AssignmentNotificationRequest: {
            assignment_id: components["schemas"]["Uuid"];
            course_id: components["schemas"]["Uuid"];
            title: string;
            due_at?: components["schemas"]["Timestamp"] | null;
            published_at: components["schemas"]["Timestamp"];
            /** @description Target sections. Empty or omitted means no section narrowing, i.e. the whole course. */
            section_ids?: components["schemas"]["Uuid"][];
            /**
             * @description Named target students. Empty or omitted means everyone in the target sections, or
             *     the whole course when no section is named.
             */
            student_ids?: components["schemas"]["Uuid"][];
        };
        /**
         * @description One assignment target to check against a course. Both arrays are optional and default to
         *     empty, which means "not narrowed on that axis" -- the same reading `AssignmentTarget` in
         *     `b3.yaml` has.
         */
        CourseTargetValidationRequest: {
            course_id: components["schemas"]["Uuid"];
            section_ids?: components["schemas"]["Uuid"][];
            student_ids?: components["schemas"]["Uuid"][];
        };
        /**
         * @description The target B4 confirmed, echoed with the ids sorted. Sorted rather than in request order
         *     on purpose: a target is a set, and returning it in the order it arrived would invite a
         *     caller to treat that order as meaningful.
         */
        CourseTargetValidation: {
            course_id: components["schemas"]["Uuid"];
            section_ids: components["schemas"]["Uuid"][];
            student_ids: components["schemas"]["Uuid"][];
        };
        /**
         * @description A one-click reminder to the students who have not submitted yet. The recipient set is
         *     decided by the caller (the teacher page knows who is missing), but it is not trusted:
         *     every id must belong to the course's current active roster or the whole request is
         *     refused with `422`.
         *
         *     `title` and `due_at` are copied into the message only. B4 does not own assignments and
         *     cannot read B3's schema, so the page that already has the assignment supplies them --
         *     exactly like `AssignmentNotificationRequest`. The fixed prompt is composed by the
         *     server; `note` is the only free text and is appended after it.
         */
        AssignmentReminderRequest: {
            title: string;
            due_at?: components["schemas"]["Timestamp"] | null;
            enrollment_ids: components["schemas"]["Uuid"][];
            /** @description Optional teacher sentence appended after the server-composed prompt. */
            note?: string;
        };
        /**
         * @description Delivery counts of one assignment's publication notification. The counts are the
         *     checked result: `sent_count` counts messages the SMTP server accepted, `failed_count`
         *     counts attempted deliveries that failed, and the three `skipped_*` counts name the
         *     students that had no usable channel at publication time. A summary with `sent_count`
         *     0 and `skipped_unbound_count` > 0 means "nothing was delivered", never "delivered".
         */
        AssignmentNotificationSummary: {
            notification_id: components["schemas"]["Uuid"];
            /**
             * @description Which campaign this summary describes. A caller that asked for `reminder` can check
             *     this field instead of assuming: while an older B4 ignores the `kind` parameter, the
             *     answer still says `publication`, and the page must not present those rows as the
             *     reminder's own evidence.
             * @enum {string}
             */
            kind: "publication" | "reminder";
            assignment_id: components["schemas"]["Uuid"];
            course_id: components["schemas"]["Uuid"];
            /** @enum {string} */
            status: "pending" | "sending" | "completed" | "partial" | "failed";
            recipient_total: number;
            sent_count: number;
            pending_count: number;
            failed_count: number;
            skipped_unbound_count: number;
            skipped_no_contact_count: number;
            skipped_inactive_count: number;
            created_at: components["schemas"]["Timestamp"];
            updated_at: components["schemas"]["Timestamp"];
        };
        /**
         * @description One intended recipient of an assignment notification. `student_number`/`display_name`
         *     are the roster values recorded at publication time, so the row stays meaningful after
         *     the roster changes. `reason_code`/`reason_detail` explain skipped and failed rows; a
         *     skipped row is never presented as sent.
         */
        AssignmentNotificationDelivery: {
            delivery_id: components["schemas"]["Uuid"];
            student_number: string;
            display_name: string;
            section_id: components["schemas"]["Uuid"];
            class_id: components["schemas"]["Uuid"];
            user_id?: components["schemas"]["Uuid"] | null;
            /** @enum {string} */
            status: "pending" | "sending" | "sent" | "failed" | "skipped_unbound" | "skipped_no_contact" | "skipped_inactive";
            /** @enum {string|null} */
            reason_code?: null | "smtp_error" | "mail_not_configured" | "no_account" | "no_email" | "inactive_account";
            reason_detail?: string | null;
            attempts: number;
            sent_at?: components["schemas"]["Timestamp"] | null;
            updated_at: components["schemas"]["Timestamp"];
        };
        /**
         * @description One row of a section's roster. Recorded by CHG-0007: the operation previously
         *     returned an undocumented body ("Page of enrollments.").
         *
         *     `student_id` was added by the same change because its absence made a required
         *     feature impossible: B2's grade rows identify a student only by platform user id,
         *     while the roster exposed only `student_number`/`display_name` — and B2 legitimately
         *     cannot supply those (it owns only the `b2` schema, so its `student_number` and
         *     `display_name` are always null by design). With no shared key, a client could not
         *     answer "who has not submitted yet" without dumping the admin-only user list.
         *     `student_id` is the platform user id and is **nullable**: a roster row that was
         *     never matched to a user account has none (the column is nullable in `b4`).
         *
         *     `enrollment_status` is 补退选状态 (v0.46.0): the default `normal` for a first import
         *     or an unchanged row; when a class that already has a roster is imported again, a
         *     student who is new relative to the existing roster (or who returns after having
         *     been marked `dropped`) is `added` (补选), and an existing student missing from the
         *     new file is `dropped` (退选). A dropped row stays in the roster so the teacher can
         *     still see it; it is never silently deleted.
         */
        EnrollmentPublic: {
            enrollment_id: components["schemas"]["Uuid"];
            course_id: components["schemas"]["Uuid"];
            section_id: components["schemas"]["Uuid"];
            class_id: components["schemas"]["Uuid"];
            class_name?: string;
            student_id?: components["schemas"]["Uuid"] | null;
            student_number: string;
            display_name: string;
            is_active: boolean;
            /**
             * @description 补退选状态：normal=正常（默认/未变动），added=补选，dropped=退选
             * @enum {string}
             */
            enrollment_status: "normal" | "added" | "dropped";
            updated_at?: components["schemas"]["Timestamp"];
        };
        /**
         * @description The authenticated caller's own account facts (CHG-0032). Deliberately minimal: it exists
         *     so a student can render the required mail-submission body fields (name/student number)
         *     without the roster endpoint (staff-only). No e-mail address and no other user's data.
         */
        CurrentUser: {
            user_id: components["schemas"]["Uuid"];
            username: string;
            display_name: string;
            student_number?: string | null;
            roles: components["schemas"]["Role"][];
            /**
             * @description The caller's own active course enrollments (v0.32.0), each with its section and
             *     class. Empty for staff-only accounts. This is how a student can see -- and switch
             *     between -- every course they belong to without reading a staff-only roster.
             */
            memberships: components["schemas"]["MyMembership"][];
            /** @description Allowlist class names the caller belongs to (by student_number + display_name). */
            registered_classes?: string[];
        };
        UserSummary: {
            user_id: components["schemas"]["Uuid"];
            /** @description Login identifier. Required in the summary: it is the only field by which an administrator can recognise or look up an account, and an admin screen that cannot show it is unusable (RQ-B-4-50). */
            username: string;
            display_name: string;
            student_number?: string | null;
            roles: components["schemas"]["Role"][];
            /**
             * @description Whether the account may sign in. `deleteUser` is a **soft** deactivation and
             *     `activateUser` is its soft inverse, so this is the only field that distinguishes a
             *     deactivated account from a usable one: an admin screen that omits it has no way to
             *     say whether either `204` actually took effect, and RQ-B-4-50 requires the account
             *     state to be visible.
             */
            is_active: boolean;
            /**
             * @description Last modification. It is the value `updateUser.expected_updated_at` is compared
             *     against, so it is required here: without it a client can only send a timestamp it
             *     guessed, and concurrent administrator edits either always conflict or never do.
             */
            updated_at: components["schemas"]["Timestamp"];
            created_at?: components["schemas"]["Timestamp"];
            /** @description Allowlist class names matched by this user's student_number and display_name. */
            registered_classes?: string[];
            /** @description Active course/section/class enrollments bound to this user. */
            course_bindings?: components["schemas"]["MyMembership"][];
        };
        /**
         * @description One imported allowlist, i.e. one class. `class_name` is derived from the file name: a
         *     teacher names the file after the class, so there is no second place to type it.
         */
        AllowlistBatch: {
            batch_id: components["schemas"]["Uuid"];
            class_name: string;
            filename?: string;
            row_count: number;
            uploaded_at: components["schemas"]["Timestamp"];
        };
        AllowlistEntry: {
            entry_id: components["schemas"]["Uuid"];
            student_number: string;
            display_name: string;
        };
        /**
         * @description Rename request. `title` is the only writable field (see `updateCourse`); an empty or
         *     whitespace-only title is refused rather than coerced, because a blank course name is
         *     indistinguishable from a rendering bug later.
         */
        CourseRename: {
            title: string;
            /**
             * @description Optional. **Omitted** leaves the stored code unchanged; `null` (or an empty string)
             *     clears it. The distinction matters because clearing a label is a deliberate act,
             *     while a rename that happens not to mention the code must not silently drop it.
             */
            course_code?: string | null;
            expected_updated_at: components["schemas"]["Timestamp"];
        };
        /**
         * @description A course as the API returns it, for reads and for the create response. The create
         *     response previously carried only `course_id`, so a client could not show the new
         *     course without a second round trip.
         */
        CoursePublic: {
            course_id: components["schemas"]["Uuid"];
            /** @description Optional label; null means the course was created without one. */
            course_code: string | null;
            section_count: number;
            /** @description Ordered section codes under this course. */
            section_codes?: string[];
            title: string;
            updated_at: components["schemas"]["Timestamp"];
        };
        /**
         * @description A section (课序) of a course. Defined here because the read and create responses
         *     had no schema, which forced the client to guess which key carried the identifier
         *     and which one carried the label.
         */
        SectionPublic: {
            section_id: components["schemas"]["Uuid"];
            course_id: components["schemas"]["Uuid"];
            section_code: string;
            term?: string | null;
            class_count?: number;
            enrollment_count: number;
            created_at?: components["schemas"]["Timestamp"] | null;
        };
        /**
         * @description Parse preview for a roster import. `database.schema` of B4 is untouched while
         *     the import sits in `previewed`. Rows that fail validation appear in `rejected`
         *     with a reason; they are never dropped silently.
         */
        RosterImportPreview: {
            roster_import_id: components["schemas"]["Uuid"];
            /** @enum {string} */
            status: "uploaded" | "parsed" | "mapping_required" | "validating" | "previewed" | "committed" | "rejected" | "failed_parse";
            course_id: components["schemas"]["Uuid"];
            section_id: components["schemas"]["Uuid"];
            class_id: components["schemas"]["Uuid"];
            detected_columns: string[];
            proposed_mapping?: {
                [key: string]: string;
            };
            accepted_rows?: components["schemas"]["RosterRowPreview"][];
            rejected_rows?: components["schemas"]["RosterRowPreview"][];
            /** @description 1-based row number where the table header was located. */
            header_row_number?: number | null;
            document_metadata?: components["schemas"]["RosterDocumentMetadata"] | null;
            course_verification?: components["schemas"]["RosterCourseVerification"] | null;
            /** @description Non-blocking parse notices (for example numeric student numbers that may lose leading zeros). */
            warnings?: string[];
            created_at?: components["schemas"]["Timestamp"];
        };
        /** @description Non-PII course metadata extracted from leading document rows for preview only; never persisted as student data. */
        RosterDocumentMetadata: {
            course_name?: string | null;
            course_code?: string | null;
            section_code?: string | null;
            semester?: string | null;
            instructor?: string | null;
        };
        /** @description Comparison between the course/section declared in the document metadata and the selected import target. */
        RosterCourseVerification: {
            /** @enum {string} */
            status: "matched" | "mismatched" | "unavailable";
            file_course_code?: string | null;
            file_section_code?: string | null;
            selected_course_code: string;
            selected_section_code: string;
            message: string;
        };
        RosterRowPreview: {
            row_number: number;
            /** @description Normalized field values for review. Contains student identity fields; returned only to authorized callers. */
            values?: {
                [key: string]: unknown;
            };
            /** @description Why the row was rejected; required for entries in rejected_rows. */
            reason?: string | null;
        };
        /** @description One loaded module as observed at runtime by the composition host. */
        RegisteredModule: {
            module: string;
            contract_version: string;
            provides: string[];
            requires: string[];
            routes: string[];
            publishes: string[];
            subscribes: string[];
            /** @enum {string} */
            database_schema: "none" | "b2" | "b3" | "b4";
            migration_head: string;
            healthy: boolean;
            detail?: string;
        };
        /** @enum {string} */
        Role: "student" | "teacher" | "admin";
        /**
         * Format: uuid
         * @description UUID v4 (RFC 9562), generated by the owning module. See MAIN/docs/api/identifiers.md.
         */
        Uuid: string;
        /** @description Authorization scope resolved server-side from the verified token. Never trusted from the client. */
        CourseScope: {
            course_id: components["schemas"]["Uuid"];
            section_id?: components["schemas"]["Uuid"];
        };
        /**
         * @description RFC 9457 problem details. Never carries stack traces, SQL or internal paths.
         *
         *     **The status code's meaning is a hard constraint; the order between competing codes is
         *     not.** Each code keeps exactly one meaning (`governance.md` section 2.2): `401` is
         *     "not authenticated", `403` is "authenticated but not permitted", `404` is "permitted but
         *     absent", `422` is "well-formed but semantically invalid". That part is guaranteed.
         *
         *     When more than one code applies to the same request, **their relative order is not
         *     guaranteed and consumers must handle each independently.** This is stated rather than
         *     left implicit because modules genuinely differ here and both ways are defensible: B2 and
         *     B4 authenticate before validating (B2 defers parameter parsing to its service layer so
         *     that it has a single Problem Details producer), while B3 lets the framework validate
         *     first. See `CHG-0021` section 2.6 for the measurements. A client that assumed one order
         *     would break against the other module.
         *
         *     Two things *are* ordered and may be relied on:
         *
         *     * **Route existence and method matching (`404` for an unknown path, `405` for a known
         *       path with the wrong method) precede both `401` and `422`.** They are routing-layer
         *       outcomes and depend on no request content. This leaks nothing new: which methods exist
         *       on which paths is written in this contract.
         *     * **`403`, `404` (resource absent) and `409` never compete with `401`** -- they are the
         *       conclusions of an *authenticated* request.
         */
        ProblemDetails: {
            /**
             * Format: uri-reference
             * @example https://autograder.local/problems/forbidden
             */
            type: string;
            /** @example Forbidden */
            title: string;
            status: number;
            detail: string;
            /** @description Request path or trace identifier */
            instance: string;
        };
        /**
         * Format: date-time
         * @description UTC RFC 3339 with millisecond precision, e.g. 2026-09-15T08:30:00.000Z.
         */
        Timestamp: string;
        /** @description Cursor pagination envelope. Offset pagination is forbidden for large tables. */
        CursorPage: {
            items: unknown[];
            next_cursor?: string | null;
        };
    };
    responses: {
        /** @description Missing, malformed or expired credentials. Does not reveal whether the principal exists. */
        Unauthorized: {
            headers: {
                [name: string]: unknown;
            };
            content: {
                "application/problem+json": components["schemas"]["ProblemDetails"];
            };
        };
        /** @description Schema-valid request rejected by a business rule. */
        UnprocessableEntity: {
            headers: {
                [name: string]: unknown;
            };
            content: {
                "application/problem+json": components["schemas"]["ProblemDetails"];
            };
        };
        /** @description Rate limit exceeded. */
        TooManyRequests: {
            headers: {
                [name: string]: unknown;
            };
            content: {
                "application/problem+json": components["schemas"]["ProblemDetails"];
            };
        };
        /** @description A required dependency is unavailable; the response names the dependency. */
        ServiceUnavailable: {
            headers: {
                [name: string]: unknown;
            };
            content: {
                "application/problem+json": components["schemas"]["ProblemDetails"];
            };
        };
        /** @description State conflict, e.g. an immutable version, a referenced version or a concurrent edit. */
        Conflict: {
            headers: {
                [name: string]: unknown;
            };
            content: {
                "application/problem+json": components["schemas"]["ProblemDetails"];
            };
        };
        /** @description Authenticated, but the role or course scope does not permit the operation. */
        Forbidden: {
            headers: {
                [name: string]: unknown;
            };
            content: {
                "application/problem+json": components["schemas"]["ProblemDetails"];
            };
        };
        /** @description Authenticated and authorized, but the resource does not exist. */
        NotFound: {
            headers: {
                [name: string]: unknown;
            };
            content: {
                "application/problem+json": components["schemas"]["ProblemDetails"];
            };
        };
        /** @description File, aggregate or attachment size limit exceeded. */
        PayloadTooLarge: {
            headers: {
                [name: string]: unknown;
            };
            content: {
                "application/problem+json": components["schemas"]["ProblemDetails"];
            };
        };
    };
    parameters: {
        /** @description W3C Trace Context. Propagated to logs, database records and emitted events. */
        Traceparent: string;
        /** @description Correlation identifier. Generated at the entry point when absent. */
        RequestId: string;
        Cursor: string;
        Limit: number;
        /** @description Alternative to a body-carried idempotency key for create operations. */
        IdempotencyKey: string;
    };
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    createSession: {
        parameters: {
            query?: never;
            header?: {
                /** @description W3C Trace Context. Propagated to logs, database records and emitted events. */
                traceparent?: components["parameters"]["Traceparent"];
                /** @description Correlation identifier. Generated at the entry point when absent. */
                "X-Request-ID"?: components["parameters"]["RequestId"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": {
                    username: string;
                    /** Format: password */
                    password: string;
                };
            };
        };
        responses: {
            /** @description Session created. */
            200: {
                headers: {
                    /** @description HttpOnly; Secure; SameSite refresh credential. Never exposed to JavaScript. */
                    "Set-Cookie"?: string;
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        /** @description Short-lived Ed25519 JWT. */
                        access_token: string;
                        /** @constant */
                        token_type: "Bearer";
                        expires_in: number;
                        /**
                         * @description Login identifier of the authenticated principal. The token itself
                         *     carries only `sub` (a UUID) by design, so without this field a
                         *     client cannot say *who* is signed in after a refresh -- the header
                         *     rendered "-" until integration caught it.
                         */
                        username: string;
                        roles: components["schemas"]["Role"][];
                        scope: components["schemas"]["CourseScope"][];
                    };
                };
            };
            401: components["responses"]["Unauthorized"];
            422: components["responses"]["UnprocessableEntity"];
            429: components["responses"]["TooManyRequests"];
            503: components["responses"]["ServiceUnavailable"];
        };
    };
    refreshSession: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Access token reissued; the refresh credential is rotated. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        access_token: string;
                        /** @constant */
                        token_type: "Bearer";
                        expires_in: number;
                        /** @description See createSession: the principal's login name, so a refreshed page can still show who is signed in. */
                        username: string;
                        roles: components["schemas"]["Role"][];
                        scope: components["schemas"]["CourseScope"][];
                    };
                };
            };
            401: components["responses"]["Unauthorized"];
        };
    };
    deleteSession: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Session invalidated. */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            401: components["responses"]["Unauthorized"];
        };
    };
    getJwks: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description JWK Set. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        keys: ({
                            /** @constant */
                            kty: "OKP";
                            /** @constant */
                            crv: "Ed25519";
                            kid: string;
                            x: string;
                            /** @constant */
                            use?: "sig";
                            /** @constant */
                            alg?: "EdDSA";
                        } & {
                            [key: string]: unknown;
                        })[];
                    };
                };
            };
        };
    };
    requestRegistrationCode: {
        parameters: {
            query?: never;
            header?: {
                /** @description W3C Trace Context. Propagated to logs, database records and emitted events. */
                traceparent?: components["parameters"]["Traceparent"];
                /** @description Correlation identifier. Generated at the entry point when absent. */
                "X-Request-ID"?: components["parameters"]["RequestId"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": {
                    /** @description Login identifier. Lowercase; must not contain "@". */
                    username: string;
                    /** Format: email */
                    email: string;
                    student_number: string;
                    display_name: string;
                };
            };
        };
        responses: {
            /** @description Code sent (or the same answer when one was already in flight). */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        expires_in_seconds: number;
                        resend_after_seconds: number;
                    };
                };
            };
            409: components["responses"]["Conflict"];
            422: components["responses"]["UnprocessableEntity"];
            429: components["responses"]["TooManyRequests"];
            503: components["responses"]["ServiceUnavailable"];
        };
    };
    createRegistration: {
        parameters: {
            query?: never;
            header?: {
                /** @description W3C Trace Context. Propagated to logs, database records and emitted events. */
                traceparent?: components["parameters"]["Traceparent"];
                /** @description Correlation identifier. Generated at the entry point when absent. */
                "X-Request-ID"?: components["parameters"]["RequestId"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": {
                    /** Format: email */
                    email: string;
                    code: string;
                    /** Format: password */
                    password: string;
                };
            };
        };
        responses: {
            /**
             * @description Account created; the caller can sign in immediately. The response also reports
             *     what the account was bound to, so "registered but sees no course" is answerable
             *     without a second call: `bound_course_count` is the number of active roster rows
             *     linked to this account (one per course), `identity_mismatch_count` counts rows
             *     whose recorded name differs from the verified registration name. Mismatched rows
             *     are deliberately **not** bound: binding two differently-named records by student
             *     number alone would merge two people, so the teacher must correct the roster.
             */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        /** Format: uuid */
                        user_id: string;
                        username: string;
                        bound_course_count: number;
                        identity_mismatch_count: number;
                        /** @description Allowlist class names matched by the registered student_number + display_name. */
                        registered_classes?: string[];
                    };
                };
            };
            409: components["responses"]["Conflict"];
            422: components["responses"]["UnprocessableEntity"];
            429: components["responses"]["TooManyRequests"];
        };
    };
    requestPasswordResetCode: {
        parameters: {
            query?: never;
            header?: {
                /** @description W3C Trace Context. Propagated to logs, database records and emitted events. */
                traceparent?: components["parameters"]["Traceparent"];
                /** @description Correlation identifier. Generated at the entry point when absent. */
                "X-Request-ID"?: components["parameters"]["RequestId"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": {
                    /** Format: email */
                    email: string;
                };
            };
        };
        responses: {
            /**
             * @description Same answer whether or not the address belongs to an active account. A code is
             *     sent only in the latter case.
             */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        expires_in_seconds: number;
                        resend_after_seconds: number;
                    };
                };
            };
            422: components["responses"]["UnprocessableEntity"];
            503: components["responses"]["ServiceUnavailable"];
        };
    };
    completePasswordReset: {
        parameters: {
            query?: never;
            header?: {
                /** @description W3C Trace Context. Propagated to logs, database records and emitted events. */
                traceparent?: components["parameters"]["Traceparent"];
                /** @description Correlation identifier. Generated at the entry point when absent. */
                "X-Request-ID"?: components["parameters"]["RequestId"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": {
                    /** Format: email */
                    email: string;
                    code: string;
                    /** Format: password */
                    new_password: string;
                };
            };
        };
        responses: {
            /** @description Password replaced; every refresh session of the account revoked. */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            422: components["responses"]["UnprocessableEntity"];
        };
    };
    listRegistrationAllowlistBatches: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Batches, newest first. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        items: components["schemas"]["AllowlistBatch"][];
                    };
                };
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
        };
    };
    listRegistrationAllowlistEntries: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                batch_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Entries of the batch. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        batch_id: components["schemas"]["Uuid"];
                        items: components["schemas"]["AllowlistEntry"][];
                    };
                };
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
        };
    };
    deleteRegistrationAllowlistBatch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                batch_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Deleted. */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
        };
    };
    deleteRegistrationAllowlistEntry: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                entry_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Removed. */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
        };
    };
    getRegistrationAllowlist: {
        parameters: {
            query?: never;
            header?: {
                /** @description W3C Trace Context. Propagated to logs, database records and emitted events. */
                traceparent?: components["parameters"]["Traceparent"];
                /** @description Correlation identifier. Generated at the entry point when absent. */
                "X-Request-ID"?: components["parameters"]["RequestId"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The active batch, or nulls when none was ever imported. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        /** Format: uuid */
                        batch_id: string | null;
                        filename: string | null;
                        row_count: number;
                        /** Format: date-time */
                        uploaded_at: string | null;
                    };
                };
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
        };
    };
    addRegistrationAllowlistBatch: {
        parameters: {
            query?: never;
            header?: {
                /** @description W3C Trace Context. Propagated to logs, database records and emitted events. */
                traceparent?: components["parameters"]["Traceparent"];
                /** @description Correlation identifier. Generated at the entry point when absent. */
                "X-Request-ID"?: components["parameters"]["RequestId"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": {
                    /** Format: binary */
                    file: string;
                };
            };
        };
        responses: {
            /** @description Allowlist batch added (or the same-named class replaced). */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        /** Format: uuid */
                        batch_id: string;
                        class_name: string;
                        row_count: number;
                        skipped_row_count: number;
                        duplicate_student_numbers?: string[];
                        replaced: boolean;
                        content_sha256: string;
                    };
                };
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            413: components["responses"]["PayloadTooLarge"];
            422: components["responses"]["UnprocessableEntity"];
        };
    };
    lookupIdentityByEmail: {
        parameters: {
            query: {
                /** @description The sender address, matched case-insensitively after trimming. */
                email: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The account registered with that address. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["InternalIdentity"];
                };
            };
            401: components["responses"]["Unauthorized"];
            404: components["responses"]["NotFound"];
            422: components["responses"]["UnprocessableEntity"];
        };
    };
    getInternalUserAuthorization: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The account's current roles and memberships. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["InternalUserAuthorization"];
                };
            };
            401: components["responses"]["Unauthorized"];
            404: components["responses"]["NotFound"];
        };
    };
    getInternalCourse: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The course metadata. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["InternalCourse"];
                };
            };
            401: components["responses"]["Unauthorized"];
            404: components["responses"]["NotFound"];
        };
    };
    validateCourseTargets: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CourseTargetValidationRequest"];
            };
        };
        responses: {
            /** @description Every named section and student belongs to the course. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CourseTargetValidation"];
                };
            };
            401: components["responses"]["Unauthorized"];
            404: components["responses"]["NotFound"];
            422: components["responses"]["UnprocessableEntity"];
        };
    };
    createAssignmentNotifications: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AssignmentNotificationRequest"];
            };
        };
        responses: {
            /** @description A notification for this assignment already existed; nothing changed. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AssignmentNotificationSummary"];
                };
            };
            /** @description Recipients materialised; delivery is pending. */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AssignmentNotificationSummary"];
                };
            };
            401: components["responses"]["Unauthorized"];
            404: components["responses"]["NotFound"];
            422: components["responses"]["UnprocessableEntity"];
        };
    };
    getAssignmentNotifications: {
        parameters: {
            query?: {
                cursor?: components["parameters"]["Cursor"];
                limit?: components["parameters"]["Limit"];
                /**
                 * @description Which campaign to read. `publication` (default) is the announcement materialised when
                 *     the assignment was published; `reminder` is the teacher's later nudge created by
                 *     `/notifications/remind`. Each campaign keeps its own recipient snapshot and its own
                 *     delivery evidence, so a reminder's failures can be read and retried on their own
                 *     without disturbing the announcement.
                 */
                kind?: "publication" | "reminder";
            };
            header?: never;
            path: {
                course_id: components["schemas"]["Uuid"];
                assignment_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The notification summary and one delivery page. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        summary: components["schemas"]["AssignmentNotificationSummary"];
                        deliveries: components["schemas"]["CursorPage"] & {
                            items?: components["schemas"]["AssignmentNotificationDelivery"][];
                        };
                    };
                };
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
        };
    };
    retryAssignmentNotifications: {
        parameters: {
            query?: {
                /**
                 * @description Which campaign to read. `publication` (default) is the announcement materialised when
                 *     the assignment was published; `reminder` is the teacher's later nudge created by
                 *     `/notifications/remind`. Each campaign keeps its own recipient snapshot and its own
                 *     delivery evidence, so a reminder's failures can be read and retried on their own
                 *     without disturbing the announcement.
                 */
                kind?: "publication" | "reminder";
            };
            header?: never;
            path: {
                course_id: components["schemas"]["Uuid"];
                assignment_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The updated notification summary. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AssignmentNotificationSummary"];
                };
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
        };
    };
    remindAssignmentStudents: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: components["schemas"]["Uuid"];
                assignment_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AssignmentReminderRequest"];
            };
        };
        responses: {
            /** @description The reminder campaign summary created by this call. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AssignmentNotificationSummary"];
                };
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
            422: components["responses"]["UnprocessableEntity"];
        };
    };
    getCurrentUser: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The caller's account facts. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CurrentUser"];
                };
            };
            401: components["responses"]["Unauthorized"];
        };
    };
    listUsers: {
        parameters: {
            query?: {
                cursor?: components["parameters"]["Cursor"];
                limit?: components["parameters"]["Limit"];
                /**
                 * @description Restrict the page to holders of that **platform** role (a course-scoped grant is
                 *     not a platform role). The filter selects rows; it never widens what a row shows.
                 */
                role?: components["schemas"]["Role"];
                /** @description Filter by account activation status (true = active only, false = deactivated only). */
                is_active?: boolean;
                /** @description Restrict to users belonging to the given allowlist or enrolled class name. */
                class_name?: string;
                /** @description Case-insensitive substring match against username, display_name, or student_number. */
                q?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Page of users. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CursorPage"] & {
                        items?: components["schemas"]["UserSummary"][];
                    };
                };
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
        };
    };
    createUser: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": {
                    display_name: string;
                    username: string;
                    student_number?: string | null;
                    /** Format: email */
                    email?: string | null;
                    roles: components["schemas"]["Role"][];
                    /**
                     * Format: password
                     * @description Hashed with Argon2id or bcrypt at rest; never logged.
                     */
                    password?: string;
                };
            };
        };
        responses: {
            /**
             * @description User created. The body carries the identity of the new account so an admin
             *     screen can name what it created (`RQ-B-4-50`): it is not a credential and it
             *     is not a second read of the user — a client that wants the full row still
             *     re-reads the list.
             */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        user_id: components["schemas"]["Uuid"];
                    };
                };
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            409: components["responses"]["Conflict"];
            422: components["responses"]["UnprocessableEntity"];
        };
    };
    deleteUser: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description User deactivated; an audit record is written. */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
            /**
             * @description Refused because the target is the caller's own account. Deactivation revokes the
             *     caller's sessions, so the operation cannot be reported back to the actor that
             *     asked for it; a second administrator has to perform it.
             */
            409: components["responses"]["Conflict"];
        };
    };
    updateUser: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": {
                    display_name?: string;
                    student_number?: string | null;
                    /** Format: email */
                    email?: string | null;
                    roles?: components["schemas"]["Role"][];
                    /** @description Optimistic concurrency guard; a mismatch returns 409 rather than silently overwriting. */
                    expected_updated_at?: components["schemas"]["Timestamp"];
                };
            };
        };
        responses: {
            /** @description User updated; an audit record is written. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
            409: components["responses"]["Conflict"];
            422: components["responses"]["UnprocessableEntity"];
        };
    };
    activateUser: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description User re-activated; an audit record is written. */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
            /**
             * @description Refused because the target is the caller's own account. Activation mirrors
             *     deactivation: the state of the account performing the request cannot be changed by
             *     that request, so a second administrator has to perform it.
             */
            409: components["responses"]["Conflict"];
        };
    };
    listCourses: {
        parameters: {
            query?: {
                cursor?: components["parameters"]["Cursor"];
                limit?: components["parameters"]["Limit"];
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Page of courses. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CursorPage"] & {
                        items?: components["schemas"]["CoursePublic"][];
                    };
                };
            };
            401: components["responses"]["Unauthorized"];
        };
    };
    createCourse: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": {
                    /**
                     * @description Optional label. Omit it (or send null) and the course has no code; the course
                     *     is still identified by `course_id`, which is what rosters, assignments and
                     *     exports use. Codes that are present must be unique.
                     */
                    course_code?: string | null;
                    title: string;
                };
            };
        };
        responses: {
            /** @description Course created; the body is the stored course. */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CoursePublic"];
                };
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            409: components["responses"]["Conflict"];
        };
    };
    deleteCourse: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Retired. */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
        };
    };
    updateCourse: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CourseRename"];
            };
        };
        responses: {
            /** @description The course as stored after the rename. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CoursePublic"];
                };
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
            /** @description The course changed since `expected_updated_at` (someone else renamed it first). */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            422: components["responses"]["UnprocessableEntity"];
        };
    };
    listSections: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Sections of the course, ordered by section code. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        items: components["schemas"]["SectionPublic"][];
                    };
                };
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
        };
    };
    createSection: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: components["schemas"]["Uuid"];
                section_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": {
                    section_code: string;
                    term?: string | null;
                };
            };
        };
        responses: {
            /** @description Section created; the body is the stored section. */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SectionPublic"];
                };
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
            409: components["responses"]["Conflict"];
        };
    };
    deleteSection: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: components["schemas"]["Uuid"];
                section_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Deleted. */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
        };
    };
    listClasses: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                section_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Classes of the section, ordered by name. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        items: components["schemas"]["ClassPublic"][];
                    };
                };
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
        };
    };
    createClass: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                section_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ClassCreate"];
            };
        };
        responses: {
            /** @description The created (or already attached) class. */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ClassPublic"];
                };
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
            409: components["responses"]["Conflict"];
            422: components["responses"]["UnprocessableEntity"];
        };
    };
    deleteClass: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                class_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Deleted. */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
        };
    };
    renameClass: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                class_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ClassRename"];
            };
        };
        responses: {
            /** @description The stored class. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ClassPublic"];
                };
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
            409: components["responses"]["Conflict"];
        };
    };
    listClassEnrollments: {
        parameters: {
            query?: {
                cursor?: components["parameters"]["Cursor"];
                limit?: components["parameters"]["Limit"];
            };
            header?: never;
            path: {
                class_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Page of enrollments. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CursorPage"] & {
                        items?: components["schemas"]["EnrollmentPublic"][];
                    };
                };
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
        };
    };
    listCourseEnrollments: {
        parameters: {
            query?: {
                cursor?: components["parameters"]["Cursor"];
                limit?: components["parameters"]["Limit"];
                section_id?: components["schemas"]["Uuid"];
                class_id?: components["schemas"]["Uuid"];
            };
            header?: never;
            path: {
                course_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Page of enrollments. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CursorPage"] & {
                        items?: components["schemas"]["EnrollmentPublic"][];
                    };
                };
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
        };
    };
    getCourseRosterSummary: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                course_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Course roster summary. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RosterSummary"];
                };
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
        };
    };
    listEnrollments: {
        parameters: {
            query?: {
                cursor?: components["parameters"]["Cursor"];
                limit?: components["parameters"]["Limit"];
            };
            header?: never;
            path: {
                section_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Page of enrollments. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CursorPage"] & {
                        items?: components["schemas"]["EnrollmentPublic"][];
                    };
                };
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
        };
    };
    deleteEnrollment: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                enrollment_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Enrollment removed; an audit record is written. */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
        };
    };
    updateEnrollment: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                enrollment_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": {
                    student_number?: string;
                    display_name?: string;
                    expected_updated_at?: components["schemas"]["Timestamp"];
                };
            };
        };
        responses: {
            /** @description Enrollment updated. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
            409: components["responses"]["Conflict"];
            422: components["responses"]["UnprocessableEntity"];
        };
    };
    createRosterImport: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": {
                    /** Format: binary */
                    file: string;
                    course_id: components["schemas"]["Uuid"];
                    section_id: components["schemas"]["Uuid"];
                    class_id: components["schemas"]["Uuid"];
                };
            };
        };
        responses: {
            /** @description Import accepted for parsing. */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RosterImportPreview"];
                };
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            413: components["responses"]["PayloadTooLarge"];
            422: components["responses"]["UnprocessableEntity"];
        };
    };
    getRosterImport: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                roster_import_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Current import state and preview. Rejected rows are always listed, never dropped silently. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RosterImportPreview"];
                };
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
        };
    };
    setRosterColumnMapping: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                roster_import_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": {
                    /** @description Map of target field name to source column header. */
                    columns: {
                        [key: string]: string;
                    };
                };
            };
        };
        responses: {
            /** @description Mapping accepted; validation runs again. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
            409: components["responses"]["Conflict"];
            422: components["responses"]["UnprocessableEntity"];
        };
    };
    confirmRosterImport: {
        parameters: {
            query?: never;
            header?: {
                /** @description Alternative to a body-carried idempotency key for create operations. */
                "Idempotency-Key"?: components["parameters"]["IdempotencyKey"];
            };
            path: {
                roster_import_id: components["schemas"]["Uuid"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Commit accepted. */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
            409: components["responses"]["Conflict"];
            422: components["responses"]["UnprocessableEntity"];
        };
    };
    listAuditRecords: {
        parameters: {
            query?: {
                cursor?: components["parameters"]["Cursor"];
                limit?: components["parameters"]["Limit"];
                course_id?: components["schemas"]["Uuid"];
                from?: components["schemas"]["Timestamp"];
                to?: components["schemas"]["Timestamp"];
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Page of audit records. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
        };
    };
    listRegisteredModules: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Loaded modules and their declared capabilities. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        modules: components["schemas"]["RegisteredModule"][];
                    };
                };
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            503: components["responses"]["ServiceUnavailable"];
        };
    };
    getModuleHealth: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                module: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Module health report. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            404: components["responses"]["NotFound"];
            503: components["responses"]["ServiceUnavailable"];
        };
    };
}
