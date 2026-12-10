import { t } from "../../i18n";
import { isApiError } from "../../api/problem";
import { apiRequestRaw } from "../../api/client";
import type { EvaluationReport, GradeRow } from "../../api/types";
import { Banner, ErrorState, Spinner, StatusPill } from "../../ui/components";
import { CommentarySection } from "../commentary/CommentarySection";
import { useEvaluationReport, useRejectionDetails } from "./useGrades";
import { useState } from "react";

function RejectionDetailsSection({ runId }: { runId: string }) {
  const details = useRejectionDetails(runId, true);

  if (details.isPending) {
    return <Spinner />;
  }
  if (details.isError) {
    return (
      <Banner tone="warn" testId="rejection-details-error">
        {t("grades.rejectionDetailsFailed")}
      </Banner>
    );
  }
  if (!details.data) return null;

  const staticFindings = details.data.static_findings;
  const securityFindings = details.data.security_findings;
  if (staticFindings.length === 0 && securityFindings.length === 0) {
    return (
      <p className="muted" data-testid="rejection-details">
        {t("grades.rejectionNoDetails")}
      </p>
    );
  }

  return (
    <div className="stack" data-testid="rejection-details">
      <h3>{t("grades.rejectionDetailsTitle")}</h3>

      {staticFindings.length > 0 ? (
        <section>
          <h4>{t("grades.staticFindings")}</h4>
          <ul>
            {staticFindings.map((finding, index) => (
              <li key={`${finding.rule_id}-${index}`}>
                {finding.message}
                {finding.blocking ? `（${t("grades.findingBlocking")}）` : ""}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {securityFindings.length > 0 ? (
        <section>
          <h4>{t("grades.securityFindings")}</h4>
          <ul>
            {securityFindings.map((finding, index) => (
              <li key={`${finding.category}-${index}`}>
                {finding.message}
                {finding.blocking ? `（${t("grades.findingBlocking")}）` : ""}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}

function TeacherDetailExport({
  runId,
  rejected,
}: {
  runId: string;
  rejected: boolean;
}) {
  const [error, setError] = useState<unknown>(null);
  const path = rejected
    ? `/api/v1/evaluation-runs/${encodeURIComponent(runId)}/rejection-details`
    : `/api/v1/evaluation-runs/${encodeURIComponent(runId)}/report?view=teacher`;

  return (
    <div className="inline">
      <button
        type="button"
        className="button button--ghost"
        data-testid="download-evaluation-detail"
        onClick={() => {
          setError(null);
          void (async () => {
            try {
              const { response } = await apiRequestRaw(path, {
                accept: "application/json",
              });
              const text = await response.text();
              const blob = new Blob([text], { type: "application/json" });
              const url = URL.createObjectURL(blob);
              try {
                const anchor = document.createElement("a");
                anchor.href = url;
                anchor.download = `${rejected ? "拒绝原因" : "评测详细"}-${runId}.json`;
                document.body.appendChild(anchor);
                anchor.click();
                anchor.remove();
              } finally {
                URL.revokeObjectURL(url);
              }
            } catch (caught) {
              setError(caught);
            }
          })();
        }}
      >
        {t("grades.exportEvaluationDetail")}
      </button>
      {error ? (
        <span className="form-error" data-testid="evaluation-detail-export-error">
          {t("grades.exportEvaluationDetailFailed")}
        </span>
      ) : null}
    </div>
  );
}

/**
 * 评测详情（学生查看评测结果 & 教师查看单题批改详情共用）：
 * 只呈现 AI 评分结果与结构化 AI 评价，移除测试用例、静态检查、安全结论与技术摘要等冗余块。
 */
export function GradeDrilldown({
  runId,
  view,
  runState,
}: {
  runId: string;
  view: "student" | "teacher";
  /** 该行的终态（来自 `GradeRow.state`）。报告缺失时（failed/rejected）用于展示对应说明。 */
  runState?: GradeRow["state"];
  questionVersionId?: string;
  onBackToQuestion?: (questionVersionId: string) => void;
}) {
  const report = useEvaluationReport(runId, view);

  if (report.isPending) return <Spinner />;
  if (report.isError) {
    const missingReport = isApiError(report.error) && report.error.isNotFound;
    const friendly =
      runState === "rejected"
        ? t("grades.reportMissingRejected")
        : runState === "failed"
          ? t("grades.reportMissingFailed")
          : t("grades.reportMissing");
    return (
      <div className="stack" data-testid="grade-drilldown">
        {missingReport ? (
          <Banner tone="info" testId="report-missing">
            {friendly}
          </Banner>
        ) : (
          <ErrorState error={report.error} />
        )}
        {runState === "rejected" ? <RejectionDetailsSection runId={runId} /> : null}
        {view === "teacher" && runState === "rejected" ? (
          <TeacherDetailExport runId={runId} rejected />
        ) : null}
        {runState !== "rejected" ? <CommentarySection runId={runId} /> : null}
      </div>
    );
  }
  if (!report.data) return <Banner tone="warn">{t("grades.reportUnavailable")}</Banner>;

  const data: EvaluationReport = report.data;
  const state = data.state ?? runState ?? "completed";

  return (
    <div className="stack" data-testid="grade-drilldown">
      <div className="stack" data-testid="score-region">
        <div className="inline">
          <StatusPill
            tone={
              data.state === "completed" ? "ok" : data.state === "rejected" ? "warn" : "bad"
            }
          >
            {t(`submit.terminal.${data.state}`)}
          </StatusPill>
          {state === "completed" ? (
            <strong className="score-authoritative" data-testid="authoritative-score">
              {t("grades.overall")}：{data.overall.score} / {data.overall.max_score} ·{" "}
              {data.overall.is_pass ? t("grades.pass") : t("grades.fail")}
            </strong>
          ) : (
            <strong className="score-authoritative" data-testid="authoritative-score">
              {t("grades.notScored")}
            </strong>
          )}
        </div>
        {/* 双轨分解：最终分是用例轨与 AI 轨按题目权重合成的，学生/教师必须能看出这两半。 */}
        {state === "completed" && data.overall.dual_track ? (
          <div className="stack" data-testid="dual-track-breakdown">
            <p className="muted">
              {t("grades.dualTrackCase", {
                ratio: data.overall.dual_track.case_ratio,
                score: data.overall.dual_track.case_score,
                max: data.overall.dual_track.case_max,
                percent: data.overall.dual_track.case_percent,
              })}
            </p>
            <p className="muted">
              {data.overall.dual_track.ai_available
                ? t("grades.dualTrackAi", {
                    score: data.overall.dual_track.ai_score ?? 0,
                    percent: data.overall.dual_track.ai_percent,
                  })
                : t("grades.dualTrackAiUnavailable", {
                    percent: data.overall.dual_track.ai_percent,
                  })}
            </p>
          </div>
        ) : null}
        <CommentarySection runId={runId} />
        {view === "teacher" && (
          <div className="inline">
            <TeacherDetailExport runId={runId} rejected={false} />
            <a
              className="button button--ghost"
              href={`/app/ops/logs?tab=search&submission_id=${encodeURIComponent(data.submission_id ?? runId)}`}
              data-testid="view-related-logs"
            >
              {t("opsLogs.deepLink.viewLogs")}
            </a>
          </div>
        )}
      </div>
    </div>
  );
}
