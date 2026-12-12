import { useMemo, useState } from "react";
import { t, type MessageKey } from "../../i18n";
import type { RosterImportPreview, RosterRowPreview } from "../../api/types";
import { collectColumns, type OpaqueRow } from "../../api/opaque";
import { maskCellValue } from "../../ui/masking";
import {
  Banner,
  ErrorState,
  Field,
  Panel,
  Spinner,
  StatusPill,
  Table,
} from "../../ui/components";
import { describeApiError, isApiError } from "../../api/problem";
import {
  courseLabel,
  loadedCourses,
  useClasses,
  useCourses,
  useSections,
} from "../../api/directory";
import {
  TARGET_FIELDS,
  duplicateAssignments,
  fieldMessageKey,
  isCommitted,
  isPreviewable,
  needsMapping,
  validateMapping,
  type MappingDraft,
  type TargetField,
} from "./mapping";
import {
  useConfirmRosterImport,
  useCreateRosterImport,
  useRosterImport,
  useSetRosterMapping,
} from "./useRosterImport";
import { Select } from "../../ui/Select";

/**
 * 名单导入（P12 的「导入名单」标签 / v0.32.0 班级级导入）。
 *
 * 流程身份是服务端的 `roster_import_id`，由调用方放进 URL：
 * 刷新、复制链接、浏览器后退都能恢复同一个任务，而组件里的 state 只保存还没提交的文件。
 * 确认前的一切（解析、列映射、逐行校验）都只写任务暂存区，不写正式名单。
 *
 * 上传前必须选清 **课程 → 课序 → 班级**：三者是服务端校验归属的依据，关系不清时
 * （任何一层为空）页面不发请求，而不是让服务端用 422 再告诉用户。
 */

const STATUS_TONE: Record<RosterImportPreview["status"], "ok" | "warn" | "bad" | "idle"> = {
  uploaded: "idle",
  parsed: "idle",
  mapping_required: "warn",
  validating: "warn",
  previewed: "ok",
  committed: "ok",
  rejected: "bad",
  failed_parse: "bad",
};

const STATUS_MESSAGE: Record<RosterImportPreview["status"], MessageKey> = {
  uploaded: "import.status.uploaded",
  parsed: "import.status.parsed",
  mapping_required: "import.status.mapping_required",
  validating: "import.status.validating",
  previewed: "import.status.previewed",
  committed: "import.status.committed",
  rejected: "import.status.rejected",
  failed_parse: "import.status.failed_parse",
};

function statusLabel(status: RosterImportPreview["status"]): string {
  return t(STATUS_MESSAGE[status]);
}

function RosterRowsTable({ rows, rejected }: { rows: RosterRowPreview[]; rejected: boolean }) {
  const valueColumns = useMemo(
    () => collectColumns(rows.map((row) => (row.values ?? {}) as OpaqueRow)),
    [rows],
  );

  if (rows.length === 0) {
    return <p className="muted">{t("common.empty")}</p>;
  }

  return (
    <Table<RosterRowPreview>
      testId={rejected ? "rejected-rows" : "accepted-rows"}
      rows={rows}
      getRowKey={(row, index) => `${row.row_number}-${index}`}
      columns={[
        { key: "row_number", header: t("import.rowNumber"), render: (row) => row.row_number },
        ...valueColumns.map((column) => ({
          key: column,
          header: column,
          render: (row: RosterRowPreview) => {
            const values = (row.values ?? {}) as OpaqueRow;
            return maskCellValue(column, values[column]);
          },
        })),
        ...(rejected
          ? [
              {
                key: "reason",
                header: t("import.reason"),
                render: (row: RosterRowPreview) => row.reason ?? t("common.none"),
              },
            ]
          : []),
      ]}
    />
  );
}

function MappingForm({ preview }: { preview: RosterImportPreview }) {
  const [draft, setDraft] = useState<MappingDraft>({});
  const [localError, setLocalError] = useState<string[]>([]);
  const mutation = useSetRosterMapping(preview.roster_import_id);
  const duplicates = duplicateAssignments(draft);

  return (
    <form
      className="stack"
      data-testid="mapping-form"
      onSubmit={(event) => {
        event.preventDefault();
        const validation = validateMapping(draft, preview.detected_columns);
        if (duplicates.length > 0) {
          setLocalError([t("import.error.duplicateColumn", { column: duplicates.join("、") })]);
          return;
        }
        if (!validation.ok) {
          const errors: string[] = [];
          if (validation.missing.length > 0) {
            errors.push(
              t("import.error.missingMapping", {
                fields: validation.missing.map((field) => t(fieldMessageKey(field))).join("、"),
              }),
            );
          }
          if (validation.unknownColumns.length > 0) {
            errors.push(
              t("import.error.unknownColumn", { column: validation.unknownColumns.join("、") }),
            );
          }
          setLocalError(errors);
          return;
        }
        setLocalError([]);
        mutation.mutate(validation.columns);
      }}
    >
      <Banner tone="warn" testId="mapping-required-notice">
        {t("import.mappingRequired")} {t("import.notGuessing")}
      </Banner>

      <p className="muted">
        {t("import.detectedColumns")}：{preview.detected_columns.join("、")}
      </p>
      {preview.proposed_mapping && Object.keys(preview.proposed_mapping).length > 0 ? (
        <p className="muted" data-testid="proposed-mapping-reference">
          服务端建议（仅供参考，需人工确认）：
          {Object.entries(preview.proposed_mapping)
            .map(([field, column]) => `${field}→${column}`)
            .join("，")}
        </p>
      ) : null}

      <div className="form-grid">
        {TARGET_FIELDS.map((field: TargetField) => {
          const selectId = `mapping-${field}`;
          return (
            <Field
              key={field}
              label={t("import.mappingTarget", { field: t(fieldMessageKey(field)) })}
              htmlFor={selectId}
            >
              <Select
                id={selectId}
                value={draft[field] ?? ""}
                onChange={(event) => {
                  const value = event.target.value;
                  setDraft((previous) => ({ ...previous, [field]: value }));
                }}
              >
                <option value="">{t("import.unmapped")}</option>
                {preview.detected_columns.map((column) => (
                  <option key={column} value={column}>
                    {column}
                  </option>
                ))}
              </Select>
            </Field>
          );
        })}
      </div>

      {localError.length > 0 ? (
        <Banner tone="error" testId="mapping-error">
          <ul>
            {localError.map((message) => (
              <li key={message}>{message}</li>
            ))}
          </ul>
        </Banner>
      ) : null}
      {mutation.isError ? <ErrorState error={mutation.error} /> : null}

      <div className="inline">
        <button type="submit" className="button" disabled={mutation.isPending}>
          {mutation.isPending ? t("import.mappingSubmitting") : t("import.mappingSubmit")}
        </button>
      </div>
    </form>
  );
}

function classifyUploadError(error: unknown): string {
  const raw = describeApiError(error);
  const lowered = raw.toLowerCase();
  if (isApiError(error) && error.status === 413) {
    return `文件大小超出上限：${raw}`;
  }
  if (lowered.includes("encrypted")) {
    return `PDF 文件已加密，请解密后重试：${raw}`;
  }
  if (lowered.includes("scanned") || lowered.includes("no extractable text")) {
    return `检测到空白或模糊扫描件 PDF（OCR 未能提取有效名单）：${raw}`;
  }
  if (
    lowered.includes("limit") ||
    lowered.includes("exceeds") ||
    lowered.includes("more than") ||
    lowered.includes("pages")
  ) {
    return `文件内容超出解析上限：${raw}`;
  }
  if (
    lowered.includes("signature") ||
    lowered.includes("unsupported") ||
    lowered.includes("does not match") ||
    lowered.includes("not decodable")
  ) {
    return `文件格式不正确或扩展名与内容不匹配：${raw}`;
  }
  return raw;
}

function PreviewAndConfirm({ preview }: { preview: RosterImportPreview }) {
  const confirm = useConfirmRosterImport(preview.roster_import_id);
  const committed = isCommitted(preview.status);
  const verification = preview.course_verification;
  const isCourseMismatched = verification?.status === "mismatched";
  const meta = preview.document_metadata;

  return (
    <div className="stack">
      {committed ? (
        <Banner tone="success" testId="import-committed">
          {t("import.confirmed", { id: preview.roster_import_id })}
        </Banner>
      ) : (
        <Banner tone="info" testId="no-write-notice">
          {t("import.noWriteBeforeConfirm")}
        </Banner>
      )}

      {verification ? (
        <Banner
          tone={
            verification.status === "matched"
              ? "success"
              : verification.status === "mismatched"
                ? "error"
                : "warn"
          }
          testId="course-verification-banner"
        >
          <strong>{verification.message}</strong>
          {isCourseMismatched ? (
            <p className="muted">
              文件：{verification.file_course_code ?? "-"}-{verification.file_section_code ?? "-"}
              {" / "}
              所选：{verification.selected_course_code}-{verification.selected_section_code}
              （课程信息不一致，已禁止确认写入，请改选目标课程/课序号或更换文件）
            </p>
          ) : null}
        </Banner>
      ) : null}

      {meta && (meta.course_name || meta.semester || meta.instructor) ? (
        <p className="muted" data-testid="document-metadata-summary">
          {[
            meta.course_name ? `课程：${meta.course_name}` : null,
            meta.semester ? `学期：${meta.semester}` : null,
            meta.instructor ? `任课教师：${meta.instructor}` : null,
          ]
            .filter(Boolean)
            .join(" · ")}
        </p>
      ) : null}

      {preview.warnings && preview.warnings.length > 0 ? (
        <Banner tone="warn" testId="import-warnings">
          {preview.warnings.join("；")}
        </Banner>
      ) : null}

      <p className="muted" data-testid="masking-notice">
        {t("import.maskedNotice")}
      </p>

      <Panel title={t("import.acceptedRows", { count: preview.accepted_rows?.length ?? 0 })}>
        <RosterRowsTable rows={preview.accepted_rows ?? []} rejected={false} />
      </Panel>

      <Panel
        title={t("import.rejectedRows", { count: preview.rejected_rows?.length ?? 0 })}
        testId="rejected-panel"
      >
        <Banner tone="warn">{t("import.noRowDropped")}</Banner>
        <RosterRowsTable rows={preview.rejected_rows ?? []} rejected />
      </Panel>

      {!committed ? (
        <div className="inline">
          <button
            type="button"
            className="button"
            data-testid="confirm-import"
            disabled={confirm.isPending || isCourseMismatched}
            onClick={() => confirm.mutate()}
          >
            {confirm.isPending ? t("import.confirming") : t("import.confirm")}
          </button>
          <span className="muted">
            {isCourseMismatched
              ? "课程信息核对不一致，无法确认导入。"
              : t("import.idempotencyNotice")}
          </span>
        </div>
      ) : null}
      {confirm.isError ? <ErrorState error={confirm.error} /> : null}
    </div>
  );
}

export function RosterImportPanel({
  importId,
  initialCourseId = "",
  initialSectionId = "",
  onImportId,
}: {
  importId: string | null;
  initialCourseId?: string;
  initialSectionId?: string;
  /** 任务 ID 由 URL 持有：这里只把服务端返回的 id 交回去写进 query。 */
  onImportId: (id: string | null) => void;
}) {
  const [courseId, setCourseId] = useState(initialCourseId);
  const [sectionId, setSectionId] = useState(initialSectionId);
  const [classId, setClassId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [uploadError, setUploadError] = useState<unknown>(null);

  const courses = useCourses();
  const courseOptions = useMemo(() => loadedCourses(courses.data?.pages), [courses.data]);
  const sections = useSections(courseId === "" ? null : courseId);
  const classes = useClasses(sectionId === "" ? null : sectionId);
  const createImport = useCreateRosterImport();
  const previewQuery = useRosterImport(importId);
  const preview = previewQuery.data;
  const ready = courseId !== "" && sectionId !== "" && classId !== "";

  const selectedCourse = courseOptions.find((course) => course.course_id === courseId);
  const selectedSection = (sections.data ?? []).find(
    (option) => option.sectionId === sectionId,
  );
  const selectedClass = (classes.data ?? []).find((row) => row.class_id === classId);

  const expired =
    previewQuery.isError &&
    isApiError(previewQuery.error) &&
    previewQuery.error.status === 404;

  return (
    <div className="stack">
      <Panel title={t("import.scopeTitle")} testId="import-scope">
        <div className="form-grid">
          <Field label={t("import.course")} htmlFor="import-course">
            <Select
              id="import-course"
              value={courseId}
              data-testid="import-course"
              onChange={(event) => {
                setCourseId(event.target.value);
                // 换课程 = 换课序与班级的候选集合，已选的两层都不能沿用。
                setSectionId("");
                setClassId("");
              }}
            >
              <option value="">{t("import.coursePrompt")}</option>
              {courseOptions.map((course) => (
                <option key={course.course_id} value={course.course_id}>
                  {courseLabel(course)}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={t("import.section")} htmlFor="import-section">
            <Select
              id="import-section"
              value={sectionId}
              data-testid="import-section"
              disabled={courseId === ""}
              onChange={(event) => {
                setSectionId(event.target.value);
                setClassId("");
              }}
            >
              <option value="">{t("import.sectionPrompt")}</option>
              {(sections.data ?? []).map((option) => (
                <option key={option.sectionId} value={option.sectionId}>
                  {option.label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={t("import.class")} htmlFor="import-class">
            <Select
              id="import-class"
              value={classId}
              data-testid="import-class"
              disabled={sectionId === ""}
              onChange={(event) => setClassId(event.target.value)}
            >
              <option value="">{t("import.classPrompt")}</option>
              {(classes.data ?? []).map((row) => (
                <option key={row.class_id} value={row.class_id}>
                  {t("roster.import.classOption", {
                    name: row.class_name,
                    count: row.enrollment_count,
                  })}
                </option>
              ))}
            </Select>
          </Field>
        </div>
        {courses.isError ? <ErrorState error={courses.error} testId="import-courses-error" /> : null}
        {sections.isError ? <ErrorState error={sections.error} testId="import-sections-error" /> : null}
        {classes.isError ? <ErrorState error={classes.error} testId="import-classes-error" /> : null}
        {ready ? (
          <p className="muted" data-testid="import-scope-summary">
            {t("import.uploadedTo", {
              course: selectedCourse ? courseLabel(selectedCourse) : courseId,
              section: selectedSection?.label ?? sectionId,
              class: selectedClass?.class_name ?? classId,
            })}
          </p>
        ) : (
          <p className="muted" data-testid="import-scope-incomplete">
            {t("import.needsScope")}
          </p>
        )}
      </Panel>

      <Panel title={t("import.uploadTitle")}>
        <form
          className="form-grid"
          data-testid="upload-form"
          onSubmit={(event) => {
            event.preventDefault();
            setUploadError(null);
            if (!file || !ready) return;
            createImport.mutate(
              { file, courseId, sectionId, classId },
              {
                onSuccess: (created) => onImportId(created.roster_import_id),
                onError: (error) => setUploadError(error),
              },
            );
          }}
        >
          <Field label={t("import.file")} htmlFor="import-file">
            <input
              id="import-file"
              type="file"
              accept=".csv,.xlsx,.xls,.pdf,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,application/vnd.ms-excel,application/pdf"
              onChange={(event) => setFile(event.target.files?.[0] ?? null)}
            />
          </Field>

          <div className="inline">
            <button
              type="submit"
              className="button"
              data-testid="upload-submit"
              disabled={createImport.isPending || !file || !ready}
            >
              {createImport.isPending ? t("import.uploading") : t("import.upload")}
            </button>
            {importId ? (
              <button
                type="button"
                className="button button--ghost"
                data-testid="import-reset"
                onClick={() => {
                  setFile(null);
                  setUploadError(null);
                  onImportId(null);
                }}
              >
                {t("import.startOver")}
              </button>
            ) : null}
          </div>
        </form>

        {uploadError ? (
          <Banner tone="error" testId="upload-error">
            <strong>{t("import.parseFailed")}</strong>
            {/* 网络层失败与 4xx 是两回事：前者说明"请求根本没到服务端"（部署未更新、代理拦截、
                网关超时），后者才是文件或参数被拒。把状态码与 request id 一起显示，用户才能判断该
                改文件还是该找运维，而不是只看到一句 could not be completed。 */}
            <p>{classifyUploadError(uploadError)}</p>
            {isApiError(uploadError) ? (
              <p className="muted" data-testid="upload-error-status">
                HTTP {uploadError.status}
                {uploadError.problem?.instance ? ` · ${uploadError.problem.instance}` : ""}
              </p>
            ) : (
              <p className="muted" data-testid="upload-error-network">
                {t("import.uploadNetworkHint")}
              </p>
            )}
          </Banner>
        ) : null}
      </Panel>

      {importId === null ? null : previewQuery.isPending ? (
        <Spinner label={t("import.loading")} />
      ) : expired ? (
        <Banner tone="warn" testId="import-expired">
          {t("import.expired")}
        </Banner>
      ) : previewQuery.isError ? (
        <ErrorState error={previewQuery.error} testId="import-error" />
      ) : preview ? (
        <Panel title={`${t("import.title")} · ${statusLabel(preview.status)}`}>
          <div className="inline">
            <StatusPill tone={STATUS_TONE[preview.status] ?? "idle"}>
              {statusLabel(preview.status)}
            </StatusPill>
            <span className="muted">
              {t("import.detectedColumns")}：{preview.detected_columns.join("、") || t("common.none")}
            </span>
            {preview.header_row_number != null ? (
              <span className="muted" data-testid="header-row-notice">
                表头位于第 {preview.header_row_number} 行
              </span>
            ) : null}
          </div>

          {preview.status === "failed_parse" ? (
            <Banner tone="error">{t("import.parseFailed")}</Banner>
          ) : null}

          {needsMapping(preview.status) ? (
            <MappingForm preview={preview} />
          ) : isPreviewable(preview.status) || isCommitted(preview.status) ? (
            <PreviewAndConfirm preview={preview} />
          ) : preview.status === "rejected" ? (
            <Banner tone="error" testId="import-rejected">
              {t("import.status.rejected")}
            </Banner>
          ) : preview.status === "uploaded" ? (
            <Banner tone="info" testId="import-uploaded">
              {t("import.status.uploaded")}
            </Banner>
          ) : (
            <Banner tone="warn">{t("import.status.validating")}</Banner>
          )}
        </Panel>
      ) : null}
    </div>
  );
}
