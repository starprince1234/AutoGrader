import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "@tanstack/react-router";
import { useSession } from "../../auth/sessionContext";
import { t } from "../../i18n";
import { formatDateTime } from "../../ui/format";
import { courseLabel as formatCourseLabel, loadedCourses, useCourses } from "../../api/directory";
import type { IoType, QuestionDraftProposal } from "../../api/types";
import { IO_TYPE_OPTIONS, ioTypeDescription, ioTypeLabel } from "../questions/ioType";
import { FixtureEditor } from "./FixtureEditor";
import {
  Banner,
  ErrorState,
  Field,
  LoadMoreActions,
  Modal,
  PageTitle,
  Panel,
  Spinner,
} from "../../ui/components";
import { Toast } from "../../ui/Toast";
import { SafeMarkdown } from "../questions/SafeMarkdown";
import { useQuestion, useQuestionVersion } from "../questions/useQuestions";
import { AuthoringAssistancePanel, ComparisonDiagnosticsPanel } from "./AuthoringSignals";
import { AiAuthoringView } from "./AiAuthoringView";
import { CaseEditor } from "./CaseEditor";
import { ImageUploader } from "./ImageUploader";
import { StepNav } from "./StepNav";
import { STEPS, isStepComplete, type StepId } from "./steps";
import {
  LANGUAGE_OPTIONS,
  TITLE_MAX_LENGTH,
  applyProposal,
  applyProtectedContent,
  buildDraftInput,
  buildDraftSkeleton,
  courseDefaultLanguage,
  defaultDualTrackCases,
  deriveTags,
  draftFormFrom,
  emptyDraftForm,
  emptyReferenceTier,
  insertIntoStem,
  isDirty,
  parseTags,
  removeFromStem,
  syncPrimaryReference,
  type DraftForm,
  type DraftIssue,
} from "./draft";
import {
  clearAiAuthoringDraft,
  clearAuthoringDraft,
  loadAuthoringDraft,
  saveAuthoringDraft,
} from "./localDraft";
import {
  useCreateQuestion,
  useDraftContent,
  usePublishQuestionVersion,
  useUpdateQuestionDraft,
} from "./useAuthoring";
import { Select } from "../../ui/Select";

/**
 * 出题页（P08 新建 / P09 编辑，共用一个编辑器与同一条序列化路径）。
 *
 * 版面为**三步向导**：基本信息 → 题干 → 参考答案与 AI 评分细则。
 * 左侧是步骤导航，右侧一次只渲染一步；最后一步支持直接保存草稿或保存并直接发布，
 * 不再要求先编写测试用例和运行沙箱核验。
 */
/**
 * 把校验清单拼成**一条**提示：每条自带的句号去掉，用「；」连起来，最后补一个「。」
 * （否则会出现"请选择输出比较方式。；第 1 个用例的分值要大于 0。"这种两个标点连在一起的样子）。
 */
function issueMessage(issues: DraftIssue[]): string {
  const parts = issues.map((issue) => t(issue.key, issue.params).replace(/[。；;\s]+$/, ""));
  return `${parts.join("；")}。`;
}

export function AuthoringPage({
  questionId,
  generationId = null,
  onGenerationId = () => {},
  aiView = false,
  onAiViewChange = () => {},
  backTo = "questions",
}: {
  questionId: string | null;
  /** AI 候选 id（来自 URL）。刷新后用它取回**服务端原始候选**。 */
  generationId?: string | null;
  onGenerationId?: (next: string | null) => void;
  /** 「AI 出题」视图（来自 URL）。新建题目之外不提供该视图。 */
  aiView?: boolean;
  onAiViewChange?: (next: boolean) => void;
  /**
   * 进入本页的来源：`detail` = 从题目详情页点「编辑草稿 / 另存为新版本」进来的，
   * 右上角按钮显示「返回题目」并回到那道题；`questions` = 从题库列表进来的。
   */
  backTo?: "questions" | "detail";
}) {
  const session = useSession();
  const ownerId = session.subject ?? session.username;
  const draftScope = questionId ?? "new";
  const draftKey = ownerId ? `${ownerId}:${draftScope}` : null;

  const courses = useCourses();
  const courseOptions = loadedCourses(courses.data?.pages);
  const question = useQuestion(questionId ?? "");
  // 最新版本决定两件事：就地改还是新建版本，以及适配器/上限的可读回值。
  const newestVersionId = question.data?.versions?.[0]?.question_version_id ?? null;
  const newestVersion = useQuestionVersion(newestVersionId);
  const createQuestion = useCreateQuestion();
  const updateQuestion = useUpdateQuestionDraft();
  const publishQuestionVersion = usePublishQuestionVersion();
  const navigate = useNavigate();

  // 课程刻意**不预选**：新建题目会写进某个课程，而下拉默认值会让"点错一下"
  // 变成"在另一门课里建了一道题"。编辑路径用题目自己的课程（服务端会再次校验）。
  const [courseId, setCourseId] = useState("");
  const [form, setForm] = useState<DraftForm>(() => emptyDraftForm());
  const [baseline, setBaseline] = useState<DraftForm>(() => emptyDraftForm());
  const [savedVersionId, setSavedVersionId] = useState<string | null>(null);
  const [leaveConfirm, setLeaveConfirm] = useState(false);
  const [step, setStep] = useState<StepId>("basic");
  const [localRestoredAt, setLocalRestoredAt] = useState<string | null>(null);
  const hydratedKeyRef = useRef<string | null>(null);
  const stemTextareaRef = useRef<HTMLTextAreaElement | null>(null);
  const pendingStemSelectionRef = useRef<{ start: number; end: number } | null>(null);
  const latestDraftRef = useRef<{
    ownerId: string;
    scope: string;
    courseId: string;
    step: StepId;
    form: DraftForm;
    hasLocalEdits: boolean;
  } | null>(null);

  const handleCourseChange = useCallback(
    (nextCourseId: string) => {
      setCourseId(nextCourseId);
      if (questionId === null) {
        const matched = courseOptions.find((course) => course.course_id === nextCourseId);
        const defaultLang = courseDefaultLanguage(matched?.course_code);
        if (defaultLang) {
          setForm((prev) => ({ ...prev, language: defaultLang }));
        }
      }
    },
    [courseOptions, questionId],
  );
  // 一条红色提示（2.0：原本常驻在顶部白框里的提示改成屏幕中间一闪而过）。`key` 让同一句话
  // 再次触发时重新计时，而不是"看起来没反应"。
  const [toast, setToast] = useState<{ key: number; message: string } | null>(null);
  const showToast = useCallback((message: string) => {
    setToast({ key: Date.now(), message });
  }, []);

  useEffect(() => {
    const pending = pendingStemSelectionRef.current;
    const textarea = stemTextareaRef.current;
    if (!pending || !textarea) return;
    pendingStemSelectionRef.current = null;
    textarea.focus();
    textarea.setSelectionRange(pending.start, pending.end);
  }, [form.stemMarkdown]);

  const insertMathSnippet = useCallback(
    (kind: "inline" | "block") => {
      const textarea = stemTextareaRef.current;
      const current = form.stemMarkdown;
      const start = textarea ? textarea.selectionStart : current.length;
      const end = textarea ? textarea.selectionEnd : current.length;
      const selected = current.slice(start, end);
      const hasSelection = start !== end;
      const inner = hasSelection
        ? selected
        : kind === "inline"
          ? "x^2"
          : "\\sum_{i=1}^{n} i";
      const prefix = kind === "inline" ? "$" : "\n$$\n";
      const suffix = kind === "inline" ? "$" : "\n$$\n";
      const snippet = `${prefix}${inner}${suffix}`;
      const nextStem = `${current.slice(0, start)}${snippet}${current.slice(end)}`;
      const selectionStart = start + prefix.length;
      pendingStemSelectionRef.current = {
        start: selectionStart,
        end: selectionStart + inner.length,
      };
      setForm((prev) => ({ ...prev, stemMarkdown: nextStem }));
    },
    [form.stemMarkdown],
  );

  // 预填只发生一次：数据到齐后填入公开 DTO 里**真的存在**的字段，之后不再覆盖用户的编辑。
  const [seeded, setSeeded] = useState(false);
  useEffect(() => {
    if (seeded || questionId === null || !question.data || !newestVersion.data) return;
    const seededForm = draftFormFrom(question.data, newestVersion.data);
    setForm(seededForm);
    setBaseline(seededForm);
    setCourseId(question.data.course_id);
    setSeeded(true);
  }, [newestVersion.data, question.data, questionId, seeded]);

  /**
   * 编辑页把**草稿自己的**参考答案与用例读回来（教师、仅草稿）。
   *
   * 没有它，编辑页只能"重新声明"用例：验证没通过时老师想改原来那条也改不了，只能再加一条。
   * 服务端只对本课程可写的人、且版本仍是草稿时放行。
   */
  const newestVersionStatus = question.data?.versions?.[0]?.status ?? null;
  /**
   * 已发布版本的内容也要读：点「另存为新版本」进来的，编辑页必须在**原题完整内容**上开始
   * （参考代码 + 全部用例，含样例/隐藏、分值、输入输出与可见性）。只读草稿时，已发布题目
   * 打开后参考代码和用例都是空的，保存下来就是一个"空的新版本"——这正是本 bug。
   * 服务端 `draft-content` 现在对已发布版本同样只读放行（写路径仍然是新建版本，不动旧版本）。
   */
  const contentReadable =
    newestVersionStatus === "draft" || newestVersionStatus === "published";
  const draftContent = useDraftContent(
    questionId !== null && contentReadable ? newestVersionId : null,
  );
  const [protectedSeeded, setProtectedSeeded] = useState(false);

  useEffect(() => {
    if (protectedSeeded || !draftContent.data) return;
    const content = draftContent.data;
    setForm((previous) => {
      // 参考答案、用例与执行声明都来自作者通道；评分方式的完整配置也在其中。
      const next = applyProtectedContent(previous, content);
      setBaseline(next);
      return next;
    });
    setProtectedSeeded(true);
  }, [draftContent.data, protectedSeeded]);

  // 保存/创建后用来跟踪最新版本与编辑模式。
  const savedVersion = useQuestionVersion(savedVersionId);
  const targetQuestionId = questionId ?? createQuestion.data?.question_id ?? null;

  const asNewVersion = question.data?.versions?.[0]?.status === "published";
  const mutation = questionId === null ? createQuestion : updateQuestion;

  const parsed = parseTags(form.tags);
  const dirty = useMemo(() => isDirty(form, baseline), [form, baseline]);
  // 教师读"哪门课"，不是内部编号：能查到就显示代码与名称，查不到留白。
  // 原题（另存为新版本时的源）的课程：只用来判断下拉里是否真的换了课程。
  const originalCourseId = question.data?.course_id ?? "";
  const localDraftReady =
    draftKey !== null &&
    (questionId === null || (seeded && (!contentReadable || protectedSeeded || draftContent.isError)));
  const hasLocalEdits =
    dirty ||
    (questionId === null && (courseId !== "" || step !== "basic")) ||
    (questionId !== null &&
      ((courseId !== "" && courseId !== originalCourseId) || step !== "basic"));

  latestDraftRef.current =
    ownerId !== null
      ? {
          ownerId,
          scope: draftScope,
          courseId,
          step,
          form,
          hasLocalEdits,
        }
      : null;

  // 「请先选择课程」：新建且还没选课进入页面时提示一次（原来常驻在顶部白框里）。
  useEffect(() => {
    if (questionId === null && courseId === "" && !aiView) {
      const existing = ownerId ? loadAuthoringDraft(ownerId, draftScope) : null;
      if (!existing || existing.courseId === "") {
        showToast(t("authoring.courseRequired"));
      }
    }
    // 只在进入页面那一刻提示一次：之后由老师自己切换课程。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // 「有还没保存的修改」：由"干净"变为"脏"时提示一次，不做常驻横幅。
  const wasDirty = useRef(false);
  useEffect(() => {
    if (dirty && !wasDirty.current) showToast(t("authoring.unsaved"));
    wasDirty.current = dirty;
  }, [dirty, showToast]);

  // 恢复本地未保存的草稿（等待服务端基线加载完成后再叠加，保证取消或放弃时仍可回到服务端原值）。
  useEffect(() => {
    if (!localDraftReady || ownerId === null || draftKey === null) return;
    if (hydratedKeyRef.current === draftKey) return;
    hydratedKeyRef.current = draftKey;
    const saved = loadAuthoringDraft(ownerId, draftScope);
    if (!saved) return;
    const restoredForm =
      questionId !== null
        ? { ...saved.form, adapterKind: baseline.adapterKind }
        : saved.form;
    wasDirty.current = isDirty(restoredForm, baseline);
    setForm(restoredForm);
    setStep(saved.step);
    if (saved.courseId !== "") {
      setCourseId(saved.courseId);
    } else if (questionId !== null) {
      setCourseId(originalCourseId);
    }
    setLocalRestoredAt(saved.updatedAt);
  }, [baseline, draftKey, draftScope, localDraftReady, originalCourseId, ownerId, questionId]);

  // 自动保存到浏览器本地（300ms 防抖）：刷新后仍可继续当前步骤与填写内容。
  useEffect(() => {
    if (draftKey === null || ownerId === null || hydratedKeyRef.current !== draftKey) return;
    if (!hasLocalEdits) {
      clearAuthoringDraft(ownerId, draftScope);
      return;
    }
    const timer = window.setTimeout(() => {
      saveAuthoringDraft({
        ownerId,
        scope: draftScope,
        courseId,
        step,
        form,
        updatedAt: new Date().toISOString(),
      });
    }, 300);
    return () => window.clearTimeout(timer);
  }, [courseId, draftKey, draftScope, form, hasLocalEdits, ownerId, step]);

  // 页面刷新或标签页隐藏前同步落盘，避免刚输入完立即按 F5 时 300ms 防抖尚未触发。
  useEffect(() => {
    const flushLocalDraft = () => {
      const latest = latestDraftRef.current;
      if (!latest || !latest.hasLocalEdits) return;
      if (hydratedKeyRef.current !== `${latest.ownerId}:${latest.scope}`) return;
      saveAuthoringDraft({
        ownerId: latest.ownerId,
        scope: latest.scope,
        courseId: latest.courseId,
        step: latest.step,
        form: latest.form,
        updatedAt: new Date().toISOString(),
      });
    };
    window.addEventListener("pagehide", flushLocalDraft);
    return () => window.removeEventListener("pagehide", flushLocalDraft);
  }, []);

  // 浏览器级离开提示：只对"表单已改动"的页面生效，且只在真正可能丢失内容时出现。
  useEffect(() => {
    if (!dirty) return;
    const handler = (event: BeforeUnloadEvent) => {
      const latest = latestDraftRef.current;
      if (
        latest &&
        latest.hasLocalEdits &&
        hydratedKeyRef.current === `${latest.ownerId}:${latest.scope}`
      ) {
        saveAuthoringDraft({
          ownerId: latest.ownerId,
          scope: latest.scope,
          courseId: latest.courseId,
          step: latest.step,
          form: latest.form,
          updatedAt: new Date().toISOString(),
        });
      }
      event.preventDefault();
      // 现代浏览器忽略自定义文案，但设置 returnValue 是启用提示的条件。
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
  }, [dirty]);

  // 应用候选：先算出结果，再分别 set 两个 state。
  //
  // 刻意**不**在 `setForm` 的 updater 里调用 `setBaseline`：updater 必须是纯函数，
  // React 在 StrictMode 下会把它执行两次，而在 updater 里 setState 属于渲染期副作用。
  // `form` 来自本次渲染的闭包，所以拿它算一次就够（候选应用是用户显式动作，不存在
  // 同一帧内连续应用两次的情况）。
  const applyProposalToForm = useCallback(
    (proposal: QuestionDraftProposal) => {
      const next: DraftForm = {
        ...applyProposal(form, proposal),
        language: proposal.language ?? form.language,
      };
      setForm(next);
      // 候选是服务端给出的内容，不是教师的未保存编辑：应用后它就是新的基线。
      setBaseline(next);
    },
    [form],
  );

  const submit = async (alsoPublish = false) => {
    const derived = form.tags.trim() === "" ? deriveTags(form.language, form.adapterKind) : [];
    const effectiveForm =
      derived.length === 0 ? form : { ...form, tags: derived.join(", ") };
    if (effectiveForm !== form) setForm(effectiveForm);
    const build = buildDraftInput(effectiveForm, {
      newVersion: questionId !== null && asNewVersion,
      editing: questionId !== null,
    });
    if (!build.ok) {
      showToast(issueMessage(build.issues));
      return;
    }
    try {
      if (targetQuestionId === null) {
        if (courseId === "") {
          showToast(t("authoring.courseRequired"));
          return;
        }
        const created = await createQuestion.mutateAsync({
          courseId,
          input: build.input,
          generationId,
        });
        const createdVersionId = created.versions?.[0]?.question_version_id ?? null;
        if (alsoPublish && createdVersionId) {
          await publishQuestionVersion.mutateAsync({
            questionId: created.question_id,
            questionVersionId: createdVersionId,
          });
        }
        setBaseline(effectiveForm);
        if (ownerId !== null) {
          latestDraftRef.current = null;
          clearAuthoringDraft(ownerId, draftScope);
          clearAiAuthoringDraft(ownerId);
        }
        setLocalRestoredAt(null);
        void navigate({
          to: "/questions/$questionId",
          params: { questionId: created.question_id },
          search: { version: createdVersionId ?? undefined },
        });
        return;
      }
      const result = await updateQuestion.mutateAsync({
        questionId: targetQuestionId,
        input: build.input,
        asNewVersion,
        // 另存为新版本时可以换课程；课程没变就不发，避免把题目"搬"一次。
        courseId:
          asNewVersion && courseId !== "" && courseId !== originalCourseId ? courseId : null,
      });
      const versionId = result.versions?.[0]?.question_version_id ?? null;
      if (alsoPublish && versionId) {
        await publishQuestionVersion.mutateAsync({
          questionId: result.question_id,
          questionVersionId: versionId,
        });
      }
      setSavedVersionId(versionId);
      setBaseline(effectiveForm);
      if (ownerId !== null) {
        latestDraftRef.current = null;
        clearAuthoringDraft(ownerId, draftScope);
        if (questionId === null) clearAiAuthoringDraft(ownerId);
      }
      setLocalRestoredAt(null);
      void navigate({
        to: "/questions/$questionId",
        params: { questionId: result.question_id },
        search: { version: versionId ?? undefined },
      });
    } catch {
      // 错误横幅由 mutation.error / publishQuestionVersion.error 渲染。
    }
  };

  /**
   * 插图时向本页要一个题目 id：还没有题目就先在后台存一份"够上传"的最小草稿。
   *
   * 教师不需要先手动保存（2.0：插图不再要求先存草稿）。这里刻意**不跑完整保存校验**：
   * 图床挂在题目上，只要有 id 就能上传；而"标准输出比较""用例分值"是最后一步的东西，
   * 拿它们拦住插图只会让老师看到一串与插图无关的报错。真正必需的是课程、标题、题干。
   */
  const ensureQuestionIdForUpload = async (): Promise<string | null> => {
    if (targetQuestionId !== null) return targetQuestionId;
    if (courseId === "") {
      showToast(t("authoring.courseRequired"));
      return null;
    }
    const build = buildDraftSkeleton(form);
    if (!build.ok) {
      showToast(issueMessage(build.issues));
      return null;
    }
    try {
      const created = await createQuestion.mutateAsync({
        courseId,
        input: build.input,
        generationId,
      });
      setBaseline(form);
      return created.question_id;
    } catch {
      // 失败的细节由下方 `mutation.isError` 的横幅呈现，这里只需要"没拿到 id"。
      return null;
    }
  };

  /** 右上角按钮指向哪里：从详情页进来的回那道题，其余回题库列表（3.0 第 1 条）。 */
  const leaveTo = () => {
    if (backTo === "detail" && targetQuestionId !== null) {
      void navigate({
        to: "/questions/$questionId",
        params: { questionId: targetQuestionId },
        search: {
          version: savedVersion.data?.question_version_id ?? newestVersionId ?? undefined,
        },
      });
      return;
    }
    void navigate({ to: "/questions" });
  };

  const requestLeave = () => {
    if (dirty) {
      setLeaveConfirm(true);
      return;
    }
    if (ownerId !== null) {
      latestDraftRef.current = null;
      clearAuthoringDraft(ownerId, draftScope);
    }
    setLocalRestoredAt(null);
    leaveTo();
  };

  const discardLocalDraft = () => {
    if (ownerId !== null) {
      clearAuthoringDraft(ownerId, draftScope);
    }
    wasDirty.current = false;
    setForm(baseline);
    setCourseId(questionId !== null ? originalCourseId : "");
    setStep("basic");
    setLocalRestoredAt(null);
  };

  /**
   * 保存草稿是否可点。契约 `QuestionDraftInput` 要求 `title` 与 `stem_markdown` 非空，
   * 所以缺这两项时按钮灰着；原因由红色提示在点选图/校验失败时说明，不再占一行常驻文案。
   */
  const saveDisabled =
    mutation.isPending ||
    publishQuestionVersion.isPending ||
    courseId === "" ||
    form.title.trim() === "" ||
    form.stemMarkdown.trim() === "";

  const completed = useMemo(
    () =>
      Object.fromEntries(
        STEPS.map((definition) => [
          definition.id,
          isStepComplete(definition.id, form, courseId, { editing: questionId !== null }),
        ]),
      ) as Record<StepId, boolean>,
    [form, courseId, questionId],
  );

  const publishDisabled = saveDisabled || !completed.reference;
  const publicCaseCount = form.cases.filter((item) => item.visibleToStudent).length;
  const hiddenCases = form.cases.filter((item) => !item.visibleToStudent);
  const hiddenCaseCount = hiddenCases.length;
  const dualTrackCasesReady =
    form.executionMode !== "per_case" ||
    (publicCaseCount === 1 &&
      hiddenCaseCount === 10 &&
      hiddenCases.every(
        (item) => item.expectedStdout !== "" || item.expectedStderr !== "" || form.adapterKind === "file",
      ));

  if (questionId !== null && question.isPending) return <Spinner />;
  if (questionId !== null && question.isError) return <ErrorState error={question.error} />;

  if (questionId === null && aiView) {
    return (
      <AiAuthoringView
        courseId={courseId === "" ? null : courseId}
        courses={courseOptions}
        onCourseChange={handleCourseChange}
        form={form}
        generationId={generationId}
        onGenerationId={onGenerationId}
        onApply={applyProposalToForm}
        onApplied={() => {
          // 生成/应用草稿后直接进入第 4 步「预览与发布」，所见即所得检查学生视角与参考答案。
          setStep("preview");
          onAiViewChange(false);
        }}
        onBack={() => onAiViewChange(false)}
      />
    );
  }

  const saveButton = (
    <button
      type="button"
      className="button button--ghost"
      data-testid="authoring-save"
      disabled={saveDisabled}
      onClick={() => void submit(false)}
    >
      {mutation.isPending && !publishQuestionVersion.isPending
        ? t("authoring.saving")
        : targetQuestionId === null
          ? t("authoring.save.create")
          : asNewVersion
            ? t("authoring.save.newVersion")
            : t("authoring.save.update")}
    </button>
  );

  const saveAndPublishButton = (
    <button
      type="button"
      className="button"
      data-testid="authoring-save-publish"
      disabled={publishDisabled}
      onClick={() => void submit(true)}
    >
      {publishQuestionVersion.isPending ? t("questions.publishing") : t("authoring.saveAndPublish")}
    </button>
  );

  const stepDefinition = STEPS.find((definition) => definition.id === step) ?? STEPS[0];
  // 前四步只有「下一步」：保存动作统一放在最后一步（与检验并发布同屏）。
  const nextIndex = STEPS.findIndex((definition) => definition.id === step) + 1;
  const nextStep = STEPS[nextIndex];
  const nextRow = nextStep ? (
    <div className="inline wizard__save" data-testid="step-next-row">
      <button
        type="button"
        className="button"
        data-testid="step-next"
        onClick={() => setStep(nextStep.id)}
      >
        {t("authoring.next")}
      </button>
    </div>
  ) : null;

  return (
    <div className="stack">
      <div className="inline page-head">
        <PageTitle>
          {questionId === null ? t("authoring.titleNew") : t("authoring.titleEdit")}
        </PageTitle>
        {/* AI 出题就在标题旁边：一进页面就能选，不必先走到某一步。 */}
        {questionId === null ? (
          <button
            type="button"
            className="button"
            data-testid="authoring-ai"
            onClick={() => onAiViewChange(true)}
          >
            {t("authoring.ai.open")}
          </button>
        ) : null}
        <button
          type="button"
          className="button button--ghost page-head__end"
          data-testid="authoring-back"
          onClick={requestLeave}
        >
          {backTo === "detail" ? t("authoring.backToDetail") : t("authoring.backToList")}
        </button>
      </div>

      {/* 提示与校验原因：屏幕中间一闪而过，不再占据顶部版面。 */}
      <Toast
        key={toast?.key ?? 0}
        message={toast?.message ?? null}
        onClose={() => setToast(null)}
      />

      {mutation.isError || publishQuestionVersion.isError ? (
        <ErrorState error={(mutation.error ?? publishQuestionVersion.error)!} />
      ) : null}

      {localRestoredAt !== null ? (
        <Banner tone="info" testId="authoring-local-draft-restored">
          <div className="inline">
            <span>
              {t("authoring.localDraftRestored", {
                time: formatDateTime(localRestoredAt, t("common.none")),
              })}
            </span>
            <button
              type="button"
              className="button button--ghost"
              data-testid="authoring-discard-local-draft"
              onClick={discardLocalDraft}
            >
              {t("authoring.localDraftDiscard")}
            </button>
          </div>
        </Banner>
      ) : null}

      <div className="wizard">
        <StepNav current={step} completed={completed} onSelect={setStep} />

        <div className="wizard__body">
          {step === "basic" ? (
            <Panel title={stepDefinition.label()} testId="step-basic">
              <div className="form-grid">
                {/* 新建与「另存为新版本」用**同一个**可搜索下拉：改归属走
                    `PATCH …?as_new_version=true&course_id=…`（B3 需要源课程与目标课程的写权限）。 */}
                <Field label={t("authoring.course")} htmlFor="authoring-course">
                  <Select
                    id="authoring-course"
                    data-testid="authoring-course"
                    searchable
                    value={courseId}
                    onChange={(event) => handleCourseChange(event.target.value)}
                  >
                    <option value="">{t("common.selectPrompt")}</option>
                    {courseOptions.map((course) => (
                      <option key={course.course_id} value={course.course_id}>
                        {formatCourseLabel(course)}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field label={t("authoring.title")} htmlFor="authoring-title">
                  {/* 标题常常是一整句作业要求，单行输入框只能横向滚动、看不到全貌，而且在
                      「另存为新版本」时连光标都很难定位。这里用**同一个**可换行文本域：
                      长标题自动折行、方向键/Home/End 正常，两种流程共用一套行为。
                      换行符在 onChange 里折成空格（标题仍是单行语义，粘贴多行不会带进换行）。 */}
                  <textarea
                    id="authoring-title"
                    className="title-input"
                    data-testid="authoring-title"
                    rows={2}
                    value={form.title}
                    maxLength={TITLE_MAX_LENGTH}
                    onChange={(event) =>
                      setForm({
                        ...form,
                        title: event.target.value.replace(/[\r\n]+/g, " "),
                      })
                    }
                  />
                </Field>
                <Field label={t("authoring.language")} htmlFor="authoring-language">
                  <Select
                    id="authoring-language"
                    value={form.language}
                    onChange={(event) =>
                      setForm({ ...form, language: event.target.value as DraftForm["language"] })
                    }
                  >
                    {LANGUAGE_OPTIONS.map((language) => (
                      <option key={language} value={language}>
                        {t(`questions.language.${language}`)}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field
                  label="题目 IO 类型"
                  htmlFor="authoring-io-type"
                  hint={
                    questionId !== null
                      ? "题目 IO 类型创建后不可修改（如需更换类型请新建题目）。"
                      : ioTypeDescription(form.adapterKind)
                  }
                >
                  <Select
                    id="authoring-io-type"
                    data-testid="authoring-io-type"
                    disabled={questionId !== null}
                    value={form.adapterKind}
                    onChange={(event) =>
                      setForm({ ...form, adapterKind: event.target.value as IoType })
                    }
                  >
                    {IO_TYPE_OPTIONS.map((opt) => (
                      <option key={opt} value={opt}>
                        {ioTypeLabel(opt)}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field label={t("authoring.tags")} htmlFor="authoring-tags">
                  <input
                    id="authoring-tags"
                    value={form.tags}
                    onChange={(event) => setForm({ ...form, tags: event.target.value })}
                  />
                </Field>
              </div>
              <div className="inline" data-testid="authoring-tags-preview">
                {parsed.tags.length === 0 ? null : (
                  parsed.tags.map((tag) => (
                    <span className="pill pill--idle" key={tag}>
                      {tag}
                    </span>
                  ))
                )}
              </div>
              {parsed.invalid.length > 0 ? (
                <Banner tone="warn" testId="authoring-tags-invalid">
                  {t("authoring.tagsInvalid", { tags: parsed.invalid.join(", ") })}
                </Banner>
              ) : null}

              {form.adapterKind === "callable" ? (
                <div className="form-grid" data-testid="authoring-callable-fields">
                  <Field
                    label="入口模块名"
                    htmlFor="authoring-callable-module"
                    hint={
                      form.language === "python"
                        ? "例如 main（对应提交文件 main.py）"
                        : "例如 main（对应提交文件 main.sh，平台将 source ./main.sh）"
                    }
                  >
                    <input
                      id="authoring-callable-module"
                      data-testid="authoring-callable-module"
                      value={form.callableModule}
                      placeholder="main"
                      onChange={(event) =>
                        setForm({ ...form, callableModule: event.target.value })
                      }
                    />
                  </Field>
                  <Field
                    label={form.language === "python" ? "函数/可调用属性名" : "Shell 函数名"}
                    htmlFor="authoring-callable-attribute"
                  >
                    <input
                      id="authoring-callable-attribute"
                      data-testid="authoring-callable-attribute"
                      value={form.callableAttribute}
                      placeholder="solve"
                      onChange={(event) =>
                        setForm({ ...form, callableAttribute: event.target.value })
                      }
                    />
                  </Field>
                  <Field
                    label="默认调用参数（JSON 数组，可选）"
                    htmlFor="authoring-callable-args"
                  >
                    <input
                      id="authoring-callable-args"
                      data-testid="authoring-callable-args"
                      value={form.callableArgumentsJson}
                      placeholder='["arg1", 2]'
                      onChange={(event) =>
                        setForm({ ...form, callableArgumentsJson: event.target.value })
                      }
                    />
                  </Field>
                </div>
              ) : null}

              {form.adapterKind === "file" ? (
                <div className="stack" data-testid="authoring-file-fields">
                  <FixtureEditor
                    versionId={savedVersionId ?? (newestVersionStatus === "draft" ? newestVersionId : null)}
                    questionId={questionId}
                    fixtures={form.fixtures}
                    onChange={(fixtures) => setForm({ ...form, fixtures })}
                    disabled={
                      (savedVersionId ?? (newestVersionStatus === "draft" ? newestVersionId : null)) ===
                      null
                    }
                    disabledReason={
                      newestVersionStatus === "published" && savedVersionId === null
                        ? "已发布版本不可修改附件，请先保存为新版本草稿后再上传。"
                        : "请先保存草稿生成版本后，再上传输入/期望输出附件。"
                    }
                    onlyInputMounts={false}
                  />
                </div>
              ) : null}
              {questionId === null && (courses.hasNextPage || courses.isFetchingNextPage) ? (
                // 只在还有下一页时给入口；到末页什么都不显示（不再出现「已到末页」那行字）。
                <LoadMoreActions
                  loadedCount={courseOptions.length}
                  hasNextPage={courses.hasNextPage}
                  isFetchingNextPage={courses.isFetchingNextPage}
                  onLoadMore={() => {
                    void courses.fetchNextPage();
                  }}
                  testId="authoring-courses"
                />
              ) : null}
              {courses.isError ? <ErrorState error={courses.error} /> : null}
              {newestVersion.isError ? <ErrorState error={newestVersion.error} /> : null}
              {questionId !== null ? (
                <Banner tone="info" testId="authoring-version-mode">
                  {asNewVersion
                    ? t("authoring.newVersionNotice")
                    : t("authoring.draftVersionNotice")}
                </Banner>
              ) : null}
              {nextRow}
            </Panel>
          ) : null}

          {step === "stem" ? (
            <Panel title={stepDefinition.label()} testId="step-stem">
              <div className="grid-2">
                <div className="stack">
                  <Field
                    label={t("authoring.stem")}
                    htmlFor="authoring-stem"
                    hint={t("authoring.stemFormatHint")}
                  >
                    <textarea
                      ref={stemTextareaRef}
                      id="authoring-stem"
                      rows={14}
                      value={form.stemMarkdown}
                      onChange={(event) => setForm({ ...form, stemMarkdown: event.target.value })}
                    />
                  </Field>
                  <div className="inline" data-testid="stem-math-toolbar">
                    <button
                      type="button"
                      className="button button--ghost"
                      data-testid="insert-inline-math"
                      onClick={() => insertMathSnippet("inline")}
                    >
                      {t("authoring.insertInlineMath")}
                    </button>
                    <button
                      type="button"
                      className="button button--ghost"
                      data-testid="insert-block-math"
                      onClick={() => insertMathSnippet("block")}
                    >
                      {t("authoring.insertBlockMath")}
                    </button>
                  </div>
                </div>
                <div data-testid="authoring-stem-preview">
                  <h3>{t("authoring.stemPreview")}</h3>
                  {form.stemMarkdown.trim() === "" ? (
                    <p className="muted">{t("authoring.stemEmpty")}</p>
                  ) : (
                    <SafeMarkdown source={form.stemMarkdown} testId="authoring-preview-stem" />
                  )}
                </div>
              </div>

              <div className="inline">
                <h3>{t("authoring.image.title")}</h3>
              </div>
              <ImageUploader
                questionId={targetQuestionId}
                // 已发布版本的内容冻结（服务端 409）；其余情况只要草稿存在就能上传。
                frozen={asNewVersion && targetQuestionId !== null}
                ensureQuestionId={ensureQuestionIdForUpload}
                onInsert={(snippet) =>
                  setForm({ ...form, stemMarkdown: insertIntoStem(form.stemMarkdown, snippet) })
                }
                onRemove={(snippet) =>
                  setForm({ ...form, stemMarkdown: removeFromStem(form.stemMarkdown, snippet) })
                }
              />

              {/* 「下一步」放在这一屏的最下面：老师填完题干与图片再继续。 */}
              {nextRow}
            </Panel>
          ) : null}

          {step === "reference" ? (
            <Panel title={stepDefinition.label()} testId="step-reference">
              <div className="stack" data-testid="reference-tiers">
                <h3>{t("authoring.referenceTiersTitle")}</h3>
                {form.referenceAnswers.map((tier, index) => (
                  <div className="case-card stack" key={index} data-testid={`reference-tier-${index}`}>
                    <Field
                      label={`${t("authoring.referenceTierLabel")} (${index + 1})`}
                      htmlFor={`authoring-reference-label-${index}`}
                    >
                      <input
                        id={`authoring-reference-label-${index}`}
                        data-testid={`reference-tier-label-${index}`}
                        placeholder={t("authoring.referenceTierLabelPlaceholder")}
                        value={tier.label}
                        onChange={(event) => {
                          const nextTiers = form.referenceAnswers.map((item, itemIdx) =>
                            itemIdx === index ? { ...item, label: event.target.value } : item,
                          );
                          setForm({ ...form, referenceAnswers: nextTiers });
                        }}
                      />
                    </Field>
                    {index === 0 ? (
                      <Field label={t("authoring.referenceAnswer")} htmlFor="authoring-reference">
                        <textarea
                          id="authoring-reference"
                          rows={10}
                          value={tier.body}
                          onChange={(event) =>
                            setForm(syncPrimaryReference(form, event.target.value))
                          }
                        />
                      </Field>
                    ) : (
                      <Field
                        label={`${t("authoring.referenceTierBody")} (${index + 1})`}
                        htmlFor={`authoring-reference-${index}`}
                      >
                        <textarea
                          id={`authoring-reference-${index}`}
                          data-testid={`reference-tier-body-${index}`}
                          rows={8}
                          value={tier.body}
                          onChange={(event) => {
                            const nextTiers = form.referenceAnswers.map((item, itemIdx) =>
                              itemIdx === index ? { ...item, body: event.target.value } : item,
                            );
                            setForm({ ...form, referenceAnswers: nextTiers });
                          }}
                        />
                      </Field>
                    )}
                    {form.referenceAnswers.length > 1 ? (
                      <div className="inline">
                        <button
                          type="button"
                          className="button button--ghost"
                          data-testid={`reference-tier-remove-${index}`}
                          onClick={() => {
                            const remaining = form.referenceAnswers.filter(
                              (_item, itemIdx) => itemIdx !== index,
                            );
                            setForm({
                              ...form,
                              referenceAnswers: remaining,
                              referenceAnswer: remaining[0]?.body ?? "",
                            });
                          }}
                        >
                          {t("authoring.referenceTierRemove")}
                        </button>
                      </div>
                    ) : null}
                  </div>
                ))}
                <div className="inline">
                  <button
                    type="button"
                    className="button button--ghost"
                    data-testid="reference-tier-add"
                    onClick={() =>
                      setForm({
                        ...form,
                        referenceAnswers: [
                          ...form.referenceAnswers,
                          emptyReferenceTier(
                            `参考解法 ${form.referenceAnswers.length + 1}`,
                          ),
                        ],
                      })
                    }
                  >
                    {t("authoring.referenceTierAdd")}
                  </button>
                </div>
              </div>

              <Field
                label={t("authoring.gradingPrompt")}
                htmlFor="authoring-grading-prompt"
                hint={t("authoring.gradingPromptHint")}
              >
                <textarea
                  id="authoring-grading-prompt"
                  data-testid="authoring-grading-prompt"
                  rows={5}
                  placeholder={t("authoring.gradingPromptPlaceholder")}
                  value={form.gradingPrompt}
                  onChange={(event) => setForm({ ...form, gradingPrompt: event.target.value })}
                />
              </Field>

              <details
                className="panel"
                data-testid="authoring-cases-section"
                open={form.cases.length > 0}
              >
                <summary className="panel__title">
                  {t("authoring.casesSectionTitle", { count: form.cases.length })}
                </summary>
                <div className="stack">
                  <div className="inline">
                    <button
                      type="button"
                      className="button button--ghost"
                      data-testid="cases-fill-dual-track"
                      onClick={() =>
                        setForm({
                          ...form,
                          cases: defaultDualTrackCases(),
                          confirmCaseReplacement: true,
                        })
                      }
                    >
                      {t("authoring.casesFillTemplate")}
                    </button>
                    <span className="muted" data-testid="cases-summary-hint">
                      {t("authoring.casesDualTrackHint", {
                        publicCount: publicCaseCount,
                        hiddenCount: hiddenCaseCount,
                      })}
                    </span>
                  </div>
                  <CaseEditor
                    cases={form.cases}
                    executionMode={form.executionMode}
                    onChange={(nextCases) =>
                      setForm({
                        ...form,
                        cases: nextCases,
                        confirmCaseReplacement:
                          questionId === null ? form.confirmCaseReplacement : true,
                      })
                    }
                  />
                </div>
              </details>

              <details className="panel" data-testid="runtime-config">
                <summary className="panel__title">{t("authoring.advancedOptions")}</summary>
                <div className="form-grid">
                  <Field label={t("authoring.maxFiles")} htmlFor="authoring-max-files">
                    <input
                      id="authoring-max-files"
                      inputMode="numeric"
                      value={form.maxFiles}
                      onChange={(event) => setForm({ ...form, maxFiles: event.target.value })}
                    />
                  </Field>
                  <Field label={t("authoring.maxTotalBytes")} htmlFor="authoring-max-total-bytes">
                    <input
                      id="authoring-max-total-bytes"
                      inputMode="numeric"
                      value={form.maxTotalBytes}
                      onChange={(event) => setForm({ ...form, maxTotalBytes: event.target.value })}
                    />
                  </Field>
                </div>
              </details>

              {nextRow}
            </Panel>
          ) : null}

          {step === "preview" ? (
            <Panel title={stepDefinition.label()} testId="step-preview">
              <section className="case-card stack" data-testid="preview-student-view">
                <div className="inline page-head">
                  <h3>{t("authoring.preview.studentTitle")}</h3>
                  <div className="inline page-head__end">
                    <button
                      type="button"
                      className="button button--ghost"
                      data-testid="preview-edit-basic"
                      onClick={() => setStep("basic")}
                    >
                      {t("authoring.steps.basic")} · {t("authoring.preview.editSection")}
                    </button>
                    <button
                      type="button"
                      className="button button--ghost"
                      data-testid="preview-edit-stem"
                      onClick={() => setStep("stem")}
                    >
                      {t("authoring.steps.stem")} · {t("authoring.preview.editSection")}
                    </button>
                  </div>
                </div>
                <h4>{form.title.trim() || t("authoring.preview.emptyTitle")}</h4>
                <div className="generation-facts">
                  <span>
                    {t("authoring.language")}：{t(`questions.language.${form.language}`)}
                  </span>
                  <span>
                    {t("authoring.tags")}：
                    {parseTags(form.tags).tags.length === 0
                      ? "—"
                      : parseTags(form.tags).tags.join("、")}
                  </span>
                </div>
                {form.stemMarkdown.trim() === "" ? (
                  <p className="muted">{t("authoring.preview.emptyStem")}</p>
                ) : (
                  <SafeMarkdown source={form.stemMarkdown} testId="preview-stem" />
                )}
              </section>

              <section className="case-card stack" data-testid="preview-teacher-config">
                <div className="inline page-head">
                  <h3>{t("authoring.preview.teacherTitle")}</h3>
                  <button
                    type="button"
                    className="button button--ghost page-head__end"
                    data-testid="preview-edit-reference"
                    onClick={() => setStep("reference")}
                  >
                    {t("authoring.preview.editSection")}
                  </button>
                </div>
                <div className="stack">
                  {form.referenceAnswers.map((tier, index) => (
                    <div className="stack" key={`${index}-${tier.label}`}>
                      <strong>
                        {tier.label.trim() || `${t("authoring.referenceTierLabel")} ${index + 1}`}
                      </strong>
                      {tier.body.trim() === "" ? (
                        <p className="muted">—</p>
                      ) : (
                        <pre className="preview-code">{tier.body}</pre>
                      )}
                    </div>
                  ))}
                </div>
                <div className="stack">
                  <strong>{t("authoring.gradingPrompt")}</strong>
                  {form.gradingPrompt.trim() === "" ? (
                    <p className="muted">{t("authoring.preview.emptyGradingPrompt")}</p>
                  ) : (
                    <pre className="preview-prose">{form.gradingPrompt}</pre>
                  )}
                </div>
                <div className="stack" data-testid="preview-cases-summary">
                  <strong>{t("authoring.preview.casesTitle")}</strong>
                  <p className="muted">
                    {t("authoring.preview.casesSummary", {
                      total: form.cases.length,
                      publicCount: publicCaseCount,
                      hiddenCount: hiddenCaseCount,
                    })}
                  </p>
                  {!dualTrackCasesReady && form.cases.length > 0 ? (
                    <Banner tone="warn" testId="preview-cases-incomplete">
                      {t("authoring.preview.casesIncomplete")}
                    </Banner>
                  ) : null}
                </div>
              </section>

              {asNewVersion ? (
                <div className="stack" data-testid="authoring-revision-note">
                  <Field label={t("authoring.revisionNote")} htmlFor="authoring-revision-note">
                    <textarea
                      id="authoring-revision-note"
                      rows={2}
                      value={form.revisionNote}
                      onChange={(event) => setForm({ ...form, revisionNote: event.target.value })}
                    />
                  </Field>
                  {form.revisionNote.trim() === "" ? (
                    <Banner tone="warn" testId="authoring-revision-note-required">
                      {t("authoring.revisionNoteRequired")}
                    </Banner>
                  ) : null}
                </div>
              ) : null}

              {/* 三个动作放在**同一个 flex 行**里：原来是「保存/发布」套一层 `.wizard__save`
                  （带 12px 上边距），第三个按钮是外层兄弟，于是两者基线错位。拍平后由 `.preview-actions`
                  统一居中、底边对齐、等距。 */}
              <div className="inline preview-actions" data-testid="step-save">
                {saveButton}
                {saveAndPublishButton}
                {questionId === null ? (
                  <button
                    type="button"
                    className="button button--ghost"
                    data-testid="preview-back-to-ai"
                    onClick={() => onAiViewChange(true)}
                  >
                    {t("authoring.preview.backToAi")}
                  </button>
                ) : null}
              </div>
            </Panel>
          ) : null}


        </div>
      </div>

      {/* 信号：题目自查、AI 建议（P09 才有对象可检查）。 */}
      {targetQuestionId ? (
        <>
          <ComparisonDiagnosticsPanel questionId={targetQuestionId} />
          {questionId !== null ? <AuthoringAssistancePanel questionId={targetQuestionId} /> : null}
        </>
      ) : null}


      {leaveConfirm ? (
        <Modal title={t("authoring.leaveTitle")} onClose={() => setLeaveConfirm(false)}>
          <p>{t("authoring.leaveConfirm")}</p>
          <div className="inline">
            <button
              type="button"
              className="button button--danger"
              data-testid="authoring-leave-confirm"
              onClick={() => {
                setLeaveConfirm(false);
                if (ownerId !== null) {
                  latestDraftRef.current = null;
                  clearAuthoringDraft(ownerId, draftScope);
                }
                setLocalRestoredAt(null);
                leaveTo();
              }}
            >
              {t("authoring.leaveAction")}
            </button>
            <button
              type="button"
              className="button button--ghost"
              onClick={() => setLeaveConfirm(false)}
            >
              {t("authoring.leaveStay")}
            </button>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}
