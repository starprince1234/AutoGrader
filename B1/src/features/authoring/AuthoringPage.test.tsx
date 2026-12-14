import { afterEach, describe, expect, it } from "vitest";
import { useState } from "react";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {
  Outlet,
  RouterProvider,
  createMemoryHistory,
  createRootRoute,
  createRoute,
  createRouter,
} from "@tanstack/react-router";
import { renderWithProviders } from "../../testing/renderWithProviders";
import {
  installFetchStub,
  jsonResponse,
  problemResponse,
  type StubbedRoute,
  type FetchStub,
} from "../../testing/httpBoundary";
import {
  authoringAssistance,
  comparisonDiagnostics,
  coursePage,
  courseSummary,
  generationCapabilities,
  questionDraftGeneration,
  questionPublic,
  questionVersionPublic,
  sessionCreated,
  SHA_A,
  UUID_A,
  UUID_B,
  UUID_C,
} from "../../testing/contractFixtures";
import { signIn } from "../../auth/sessionStore";
import { setLogSink } from "../../logging/logger";
import { AuthoringPage } from "./AuthoringPage";

/**
 * 出题页：写路径、受保护字段的不可回显约束、发布门禁与两类信号面板。
 *
 * 这里刻意断言**请求体**而不只是页面文案：出题是一个写操作，"表单看起来能用"与
 * "发出去的 JSON 是契约形状"是两件事。
 */

const QUESTION_ID = questionPublic().question_id;
const DRAFT_VERSION = "00000000-0000-4000-8000-0000000000d1";
const NEW_VERSION = "00000000-0000-4000-8000-0000000000d2";

let stub: FetchStub | null = null;

afterEach(() => {
  stub?.restore();
  stub = null;
  localStorage.clear();
});

function draftQuestion() {
  return questionPublic({
    status: "draft",
    versions: [
      {
        question_version_id: DRAFT_VERSION,
        version: 1,
        status: "draft",
        published_at: "2026-09-15T07:20:00.000Z",
      },
    ],
  });
}

function publishedQuestion() {
  return questionPublic({
    status: "published",
    versions: [
      {
        question_version_id: UUID_A,
        version: 2,
        status: "published",
        published_at: "2026-09-15T07:20:00.000Z",
      },
    ],
  });
}

function baseRoutes(extra: StubbedRoute[] = []): StubbedRoute[] {
  // `extra` 排在前面：`installFetchStub` 取第一个匹配的路由，因此测试可以用同名路径覆盖默认边界。
  return [
    ...extra,
    {
      method: "POST",
      path: "/api/v1/auth/session",
      respond: () => jsonResponse(sessionCreated({ roles: ["teacher"] })),
    },
    {
      path: "/api/v1/courses",
      respond: () => jsonResponse(coursePage([courseSummary()])),
    },
    {
      path: `/api/v1/questions/${QUESTION_ID}/diagnostics`,
      respond: () => jsonResponse(comparisonDiagnostics({ findings: [] })),
    },
  ];
}

/** 出题页现在有「向导」与「AI 出题」两个视图，视图开关由父级持有（真实页面里是 URL 上的 ai）。 */
function Harness({
  questionId,
  generationId = null,
  backTo = "questions",
}: {
  questionId: string | null;
  generationId?: string | null;
  backTo?: "questions" | "detail";
}) {
  const [aiView, setAiView] = useState(false);
  return (
    <AuthoringPage
      questionId={questionId}
      generationId={generationId}
      aiView={aiView}
      onAiViewChange={setAiView}
      backTo={backTo}
    />
  );
}

function renderAuthoring(
  questionId: string | null,
  generationId: string | null = null,
  backTo: "questions" | "detail" = "questions",
) {
  const rootRoute = createRootRoute({
    // 保存成功后页面会跳到详情路由，因此根组件必须给出 Outlet，否则子路由渲染不出来。
    component: () => (
      <>
        <Harness questionId={questionId} generationId={generationId} backTo={backTo} />
        <Outlet />
      </>
    ),
  });
  const detailRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: "/questions/$questionId",
    component: () => <span>detail target</span>,
  });
  const editRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: "/questions/$questionId/edit",
    component: () => <span>edit target</span>,
  });
  const testRouter = createRouter({
    routeTree: rootRoute.addChildren([detailRoute, editRoute]),
    history: createMemoryHistory({ initialEntries: ["/"] }),
  });
  return renderWithProviders(<RouterProvider router={testRouter} />);
}

/** 课程下拉的选项来自 B4，必须先等它渲染出来再选（否则 selectOptions 找不到该值）。 */
async function selectCourse(user: ReturnType<typeof userEvent.setup>) {
  await goToStep(user, "basic");
  const courseSelect = await screen.findByLabelText("课程");
  await waitFor(() => expect(within(courseSelect).getAllByRole("option")).toHaveLength(2));
  await user.selectOptions(courseSelect, UUID_A);
}

/** 向导一次只渲染一步：每次交互前先切到对应步骤。 */
async function goToStep(
  user: ReturnType<typeof userEvent.setup>,
  id: "basic" | "stem" | "reference" | "preview",
) {
  await user.click(await screen.findByTestId(`wizard-step-${id}`));
  await screen.findByTestId(`step-${id}`);
}

/** 「高级设置」默认收起：改单次上传文件数 / 总大小上限之前先展开它。 */
async function openRuntimeConfig(user: ReturnType<typeof userEvent.setup>) {
  const details = screen.getByTestId("runtime-config") as HTMLDetailsElement;
  if (!details.open) {
    await user.click(details.querySelector("summary") as HTMLElement);
  }
  await within(details).findByLabelText("文件数上限");
}

async function selectCourseInAiPanel(user: ReturnType<typeof userEvent.setup>) {
  const panelSelect = await screen.findByLabelText("课程选择");
  await waitFor(() =>
    expect(within(panelSelect).getAllByRole("option").length).toBeGreaterThan(1),
  );
  await user.selectOptions(panelSelect, UUID_A);
}

/** 填满一次合法的新建表单（3 步出题：基本信息 → 题干 → 参考答案与评分细则）。 */
async function fillCreateForm(user: ReturnType<typeof userEvent.setup>) {
  await selectCourse(user);
  await user.type(screen.getByLabelText("题目标题"), "统计文件行数");
  await user.type(screen.getByLabelText("标签"), "Process Scheduling, unix");
  await goToStep(user, "stem");
  await user.type(screen.getByLabelText("题干"), "# 统计行数");
  await goToStep(user, "reference");
  await user.type(screen.getByLabelText("参考答案"), "print(2)");
  await goToStep(user, "preview");
}


describe("分步向导", () => {
  it("一次只显示一步；完成基本信息后左导航的圆点变成实心对勾", async () => {
    stub = installFetchStub(baseRoutes());
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);

    // 初始：只有「基本信息」这一步的内容在页面上。
    expect(await screen.findByTestId("step-basic")).toBeInTheDocument();
    expect(screen.queryByTestId("step-stem")).toBeNull();
    expect(screen.getByTestId("wizard-dot-basic")).toHaveAttribute("data-done", "false");
    expect(screen.getByTestId("wizard-dot-basic")).toHaveTextContent("");

    await selectCourse(user);
    await user.type(screen.getByLabelText("题目标题"), "统计行数");

    expect(screen.getByTestId("wizard-dot-basic")).toHaveAttribute("data-done", "true");
    expect(screen.getByTestId("wizard-dot-basic")).toHaveTextContent("✓");
    // 还没写题干，所以第二步仍是空心圆。
    expect(screen.getByTestId("wizard-dot-stem")).toHaveAttribute("data-done", "false");
  });

  it("从题目详情页进来时，右上角是「返回题目」并回到那道题", async () => {
    stub = installFetchStub(
      baseRoutes([
        { path: `/api/v1/questions/${QUESTION_ID}`, method: "GET", respond: () => jsonResponse(draftQuestion()) },
        {
          path: `/api/v1/question-versions/${DRAFT_VERSION}`,
          respond: () =>
            jsonResponse(
              questionVersionPublic({
                question_version_id: DRAFT_VERSION,
                version: 1,
                status: "draft",
                content_digest: SHA_A,
              }),
            ),
        },
      ]),
    );
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(QUESTION_ID, null, "detail");

    const back = await screen.findByTestId("authoring-back");
    expect(back).toHaveTextContent("返回题目");
    await user.click(back);
    // 回到的是那道题的详情页（测试路由渲染 detail target）。
    expect(await screen.findByText("detail target")).toBeInTheDocument();
  });

  it("前四步点「下一步」不弹任何确认框，直接进入下一步", async () => {
    stub = installFetchStub(baseRoutes());
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);

    await selectCourse(user);
    await user.type(screen.getByLabelText("题目标题"), "统计行数");
    await user.click(screen.getByTestId("step-next"));

    expect(await screen.findByTestId("step-stem")).toBeInTheDocument();
    // 没有确认弹窗，也没有"题目已保存"这类提示框（3.0：下一步不该带出保存提示）。
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.queryByTestId("authoring-saved")).toBeNull();
    expect(screen.queryByTestId("authoring-created")).toBeNull();
  });

  it("题干页的「下一步」在框体最下面（图片区之后、右下角）", async () => {
    stub = installFetchStub(baseRoutes());
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);

    await goToStep(user, "stem");
    const uploader = await screen.findByTestId("image-uploader");
    const next = screen.getByTestId("step-next");
    // 图片区在前、下一步在后：老师填完题干与图片再继续。
    expect(
      uploader.compareDocumentPosition(next) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    // 右下角对齐（`.wizard__save` 负责 flex-end）。
    expect(next.parentElement?.className).toContain("wizard__save");
  });

  it("切换步骤不丢已经填的内容", async () => {
    stub = installFetchStub(baseRoutes());
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);

    await selectCourse(user);
    await user.type(screen.getByLabelText("题目标题"), "统计行数");
    await goToStep(user, "stem");
    await user.type(screen.getByLabelText("题干"), "# 统计");

    await goToStep(user, "basic");
    expect(screen.getByLabelText("题目标题")).toHaveValue("统计行数");
    await goToStep(user, "stem");
    expect(screen.getByLabelText("题干")).toHaveValue("# 统计");
  });

  it("前两步底部只有「下一步」，保存草稿与保存并发布只在最后一步", async () => {
    stub = installFetchStub(baseRoutes());
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);

    // 第 1 步：没有保存按钮，只有"下一步"。
    expect(await screen.findByTestId("step-next")).toBeInTheDocument();
    expect(screen.queryByTestId("authoring-save")).toBeNull();

    // 第 2 步：仍只有"下一步"，没有保存草稿。
    await user.click(screen.getByTestId("step-next"));
    expect(await screen.findByTestId("step-stem")).toBeInTheDocument();
    expect(screen.getByTestId("step-next")).toBeInTheDocument();
    expect(screen.queryByTestId("authoring-save")).toBeNull();

    // 第 3 步（参考答案）：仍只有"下一步"，没有保存草稿。
    await user.click(screen.getByTestId("step-next"));
    expect(await screen.findByTestId("step-reference")).toBeInTheDocument();
    expect(screen.getByTestId("step-next")).toBeInTheDocument();
    expect(screen.queryByTestId("authoring-save")).toBeNull();

    // 第 4 步（预览与发布）：保存草稿与直接发布都在，下一步不在；没填题干时保存是灰的。
    await user.click(screen.getByTestId("step-next"));
    expect(await screen.findByTestId("step-preview")).toBeInTheDocument();
    expect(screen.queryByTestId("step-next")).toBeNull();
    expect(screen.getByTestId("authoring-save")).toBeDisabled();
    expect(screen.getByTestId("authoring-save-publish")).toBeDisabled();

    // 补齐必填项（课程 + 标题 + 题干）后可以保存。
    await goToStep(user, "basic");
    await selectCourse(user);
    await user.type(screen.getByLabelText("题目标题"), "统计行数");
    await goToStep(user, "stem");
    await user.type(screen.getByLabelText("题干"), "# 统计");
    await goToStep(user, "preview");
    expect(screen.getByTestId("authoring-save")).toBeEnabled();
    expect(screen.getByTestId("authoring-save-publish")).toBeDisabled();
    await goToStep(user, "reference");
    await user.type(screen.getByLabelText("参考答案"), "print(1)");
    await goToStep(user, "preview");
    expect(screen.getByTestId("authoring-save-publish")).toBeEnabled();
  });

  it("顶部不再有常驻白框：未保存提示改成屏幕中间一闪而过的红色提示", async () => {
    stub = installFetchStub(baseRoutes());
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);

    expect(await screen.findByTestId("step-basic")).toBeInTheDocument();
    // 白框与「取消」都没了。
    expect(screen.queryByTestId("authoring-dirty")).toBeNull();
    expect(screen.queryByTestId("authoring-cancel")).toBeNull();

    await selectCourse(user);
    await user.type(screen.getByLabelText("题目标题"), "统计行数");

    // 改动之后出现一条红色提示（不是常驻横幅）。
    const toast = await screen.findByTestId("toast");
    expect(toast).toHaveTextContent("有还没保存的修改");
    expect(toast.className).toBe("toast");
  });

  it("「返回题库列表」在右上角；没填课程时用一条短提示说明", async () => {
    stub = installFetchStub(baseRoutes());
    await signIn("teacher1", "pw");
    renderAuthoring(null);

    const back = await screen.findByTestId("authoring-back");
    expect(back).toHaveTextContent("返回题库列表");
    // 它和标题在同一行，并被推到最右。
    expect(back.closest(".page-head")).not.toBeNull();
    expect(back.className).toContain("page-head__end");
    // 「请先选择课程」以短提示出现，不再是顶部常驻文案。
    expect(await screen.findByTestId("toast")).toHaveTextContent("请先选择课程");
    expect(screen.queryByTestId("authoring-course-required")).toBeNull();
  });

  it("参考答案没填内容时第 3 步仍是空心圆，填了才算完成；步骤之间有连接线", async () => {
    stub = installFetchStub(baseRoutes());
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);

    expect(await screen.findByTestId("wizard-dot-reference")).toHaveAttribute("data-done", "false");

    await selectCourse(user);
    await user.type(screen.getByLabelText("题目标题"), "统计行数");
    await goToStep(user, "stem");
    await user.type(screen.getByLabelText("题干"), "# 统计");
    await goToStep(user, "reference");
    await user.type(screen.getByLabelText("参考答案"), "print(1)");

    expect(screen.getByTestId("wizard-dot-reference")).toHaveAttribute("data-done", "true");
    expect(screen.getByTestId("wizard-dot-reference")).toHaveTextContent("✓");

    // 连接线：上一步完成了就是实线，最后一步（预览与发布）之后不再有连接线。
    expect(screen.getByTestId("wizard-line-basic")).toHaveAttribute("data-done", "true");
    expect(screen.getByTestId("wizard-line-stem")).toHaveAttribute("data-done", "true");
    expect(screen.getByTestId("wizard-line-reference")).toHaveAttribute("data-done", "true");
    expect(screen.queryByTestId("wizard-line-preview")).toBeNull();
  });

  it("课程到末页时不再显示「已到末页」", async () => {
    stub = installFetchStub(baseRoutes());
    await signIn("teacher1", "pw");
    renderAuthoring(null);

    await screen.findByTestId("step-basic");
    // 夹具里只有一门课程且没有下一页：分页器整块不渲染。
    expect(screen.queryByTestId("authoring-courses-end")).toBeNull();
    expect(screen.queryByTestId("authoring-courses-load-more")).toBeNull();
  });

  it("「AI 出题」在页面顶端标题旁边，一进页面就能点", async () => {
    stub = installFetchStub(baseRoutes());
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);

    const ai = await screen.findByTestId("authoring-ai");
    expect(ai).toHaveTextContent("AI 出题");
    // 蓝色主按钮，和标题在同一行。
    expect(ai.className).toContain("button");
    expect(ai.className).not.toContain("button--ghost");
    expect(ai.closest(".page-head")).not.toBeNull();

    // 题干步里不再有第二个 AI 入口。
    await goToStep(user, "stem");
    expect(screen.getAllByTestId("authoring-ai")).toHaveLength(1);
  });

  it("高级设置默认收起，展开后才是单次提交文件数与大小上限", async () => {
    stub = installFetchStub(baseRoutes());
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);

    await goToStep(user, "reference");
    const details = screen.getByTestId("runtime-config") as HTMLDetailsElement;
    expect(details.open).toBe(false);

    await openRuntimeConfig(user);
    expect(details.open).toBe(true);
    expect(screen.getByLabelText("文件数上限")).toBeInTheDocument();
    expect(screen.getByLabelText("文件总大小上限")).toBeInTheDocument();
  });
});

describe("新建题目（POST /api/v1/questions）", () => {
  it("course_id 走查询参数，受保护内容进入请求体，标签按契约形状归一化", async () => {
    stub = installFetchStub(
      baseRoutes([
        {
          method: "POST",
          path: "/api/v1/questions",
          respond: () =>
            jsonResponse(
              questionPublic({
                status: "draft",
                versions: [
                  {
                    question_version_id: NEW_VERSION,
                    version: 1,
                    status: "draft",
                    published_at: "2026-09-15T07:20:00.000Z",
                  },
                ],
              }),
            ),
        },
        {
          path: `/api/v1/question-versions/${NEW_VERSION}`,
          respond: () =>
            jsonResponse(
              questionVersionPublic({
                question_version_id: NEW_VERSION,
                version: 1,
                status: "draft",
                content_digest: SHA_A,
              }),
            ),
        },
      ]),
    );
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);

    // 第 1 步只有"下一步"；保存按钮只在最后一步出现。
    expect(await screen.findByTestId("step-next")).toBeInTheDocument();
    expect(screen.queryByTestId("authoring-save")).toBeNull();
    await fillCreateForm(user);
    await user.click(screen.getByTestId("authoring-save"));

    const request = await waitFor(() => {
      const found = stub?.requests.find(
        (item) => item.method === "POST" && item.url.pathname === "/api/v1/questions",
      );
      if (!found) throw new Error("尚未发出创建请求");
      return found;
    });
    expect(request.url.searchParams.get("course_id")).toBe(UUID_A);
    const body = request.body as Record<string, unknown>;
    expect(body.title).toBe("统计文件行数");
    expect(body.reference_answer).toBe("print(2)");
    expect(body.reference_answers).toEqual([{ label: "标准参考答案", body: "print(2)" }]);
    expect(body.tags).toEqual(["process-scheduling", "unix"]);
    // 新建不携带 revision_note（契约说它只与 as_new_version 一起有意义）。
    expect(body.revision_note).toBeUndefined();
    expect(body.cases).toBeUndefined();
    expect((body.adapter as Record<string, unknown>).comparison).toEqual({
      stdout: "ignore_trailing_whitespace",
    });

    // 3.0：保存成功后直接去"查看题目"，不再停在编辑页。
    expect(await screen.findByText("detail target")).toBeInTheDocument();
  });

  it("选完图片才在后台存一份最小草稿并上传：教师不用先手动保存", async () => {
    stub = installFetchStub(
      baseRoutes([
        {
          method: "POST",
          path: "/api/v1/questions",
          respond: () => jsonResponse(questionPublic({ status: "draft" })),
        },
        {
          // 草稿建好之后页面会取回它的版本 DTO（用于渲染发布门禁）。
          path: `/api/v1/question-versions/${UUID_A}`,
          respond: () =>
            jsonResponse(
              questionVersionPublic({
                question_version_id: UUID_A,
                version: 1,
                status: "draft",
                content_digest: SHA_A,
              }),
            ),
        },
        {
          method: "POST",
          path: `/api/v1/questions/${UUID_A}/assets`,
          respond: () =>
            jsonResponse({
              asset_id: UUID_C,
              content_type: "image/png",
              size_bytes: 12,
            }),
        },
      ]),
    );
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);

    await selectCourse(user);
    await user.type(screen.getByLabelText("题目标题"), "统计行数");
    await goToStep(user, "stem");
    await user.type(screen.getByLabelText("题干"), "# 统计");

    // 「选择文件」不是假按钮：直接就能选图（不需要先保存草稿）。
    const picker = screen.getByTestId("image-pick");
    expect(picker).toBeEnabled();
    expect(screen.queryByTestId("image-need-draft")).toBeNull();

    const file = new File([new Uint8Array([1, 2, 3])], "shot.png", { type: "image/png" });
    await user.upload(screen.getByTestId("image-file") as HTMLInputElement, file);

    // 先建"够上传"的最小草稿：只发契约必需的四项，不含最后一步才填的内容。
    const createRequest = await waitFor(() => {
      const found = stub?.requests.find(
        (item) => item.method === "POST" && item.url.pathname === "/api/v1/questions",
      );
      if (!found) throw new Error("尚未发出最小草稿请求");
      return found;
    });
    const body = createRequest.body as Record<string, unknown>;
    expect(body.title).toBe("统计行数");
    expect(body.stem_markdown).toBe("# 统计");
    expect(body.language).toBe("python");
    expect((body.adapter as Record<string, unknown>).kind).toBe("stdin");
    expect(body.reference_answer).toBeUndefined();
    expect(body.cases).toBeUndefined();
    expect((body.adapter as Record<string, unknown>).comparison).toBeUndefined();

    // 再上传到那道草稿上，并把图片写进题干。
    await waitFor(() => {
      const uploadRequest = stub?.requests.find(
        (item) => item.method === "POST" && item.url.pathname === `/api/v1/questions/${UUID_A}/assets`,
      );
      expect(uploadRequest).toBeDefined();
      expect((uploadRequest?.body as Record<string, unknown>).content_type).toBe("image/png");
    });
    await waitFor(() => {
      const stem = screen.getByLabelText("题干") as HTMLTextAreaElement;
      expect(stem.value).toContain(`/api/v1/questions/${UUID_A}/assets/${UUID_C}`);
    });

    // 选错图：删除按钮把刚插入的那一行 Markdown 去掉，按钮随之消失（可以重新选）。
    await user.click(screen.getByTestId("image-remove"));
    await waitFor(() => {
      const stem = screen.getByLabelText("题干") as HTMLTextAreaElement;
      expect(stem.value).not.toContain(`/api/v1/questions/${UUID_A}/assets/${UUID_C}`);
    });
    expect(screen.queryByTestId("image-remove")).toBeNull();
  });

  it("校验失败的原因拼成一句话，不会出现「。；」连在一起", async () => {
    stub = installFetchStub(baseRoutes());
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);

    await selectCourse(user);
    await user.type(screen.getByLabelText("题目标题"), "校验拼句");
    await goToStep(user, "stem");
    await user.type(screen.getByLabelText("题干"), "# 校验");
    await goToStep(user, "reference");
    await openRuntimeConfig(user);
    const maxFiles = screen.getByLabelText("文件数上限");
    const maxBytes = screen.getByLabelText("文件总大小上限");
    await user.clear(maxFiles);
    await user.type(maxFiles, "0");
    await user.clear(maxBytes);
    await user.type(maxBytes, "0");
    await goToStep(user, "preview");
    await user.click(screen.getByTestId("authoring-save"));

    const toast = await screen.findByTestId("toast");
    const text = toast.textContent ?? "";
    expect(text).toContain("；");
    expect(text).not.toContain("。；");
    expect(text.endsWith("。")).toBe(true);
  });

  it("标签留空时按语言与运行方式自动补上（2.0 第 4 条）", async () => {
    stub = installFetchStub(
      baseRoutes([
        {
          method: "POST",
          path: "/api/v1/questions",
          respond: () => jsonResponse(questionPublic({ status: "draft" })),
        },
      ]),
    );
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);

    await selectCourse(user);
    await user.type(screen.getByLabelText("题目标题"), "统计行数");
    // 标签一个字都不填。
    await goToStep(user, "stem");
    await user.type(screen.getByLabelText("题干"), "# 统计");
    await goToStep(user, "reference");
    await user.type(screen.getByLabelText("参考答案"), "print(1)");
    await goToStep(user, "preview");
    await user.click(screen.getByTestId("authoring-save"));

    const request = await waitFor(() => {
      const found = stub?.requests.find(
        (item) => item.method === "POST" && item.url.pathname === "/api/v1/questions",
      );
      if (!found) throw new Error("尚未发出创建请求");
      return found;
    });
    // 默认语言是 Python、运行方式是命令行输入（stdin）。
    expect((request.body as Record<string, unknown>).tags).toEqual(["python", "stdin"]);
    // 补出来的标签写回输入框，教师能看到。
    await goToStep(user, "basic");
    expect(screen.getByLabelText("标签")).toHaveValue("python, stdin");
  });

  it("受保护字段留空时不发这两个键（CHG-0017：省略 = 服务端保留已存值）", async () => {
    stub = installFetchStub(
      baseRoutes([
        {
          method: "POST",
          path: "/api/v1/questions",
          respond: () =>
            jsonResponse(
              questionPublic({
                status: "draft",
                versions: [
                  {
                    question_version_id: NEW_VERSION,
                    version: 1,
                    status: "draft",
                    published_at: "2026-09-15T07:20:00.000Z",
                  },
                ],
              }),
            ),
        },
        {
          path: `/api/v1/question-versions/${NEW_VERSION}`,
          respond: () =>
            jsonResponse(
              questionVersionPublic({
                question_version_id: NEW_VERSION,
                version: 1,
                status: "draft",
                content_digest: SHA_A,
              }),
            ),
        },
      ]),
    );
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);

    await selectCourse(user);
    await user.type(screen.getByLabelText("题目标题"), "只有标题");
    await goToStep(user, "stem");
    await user.type(screen.getByLabelText("题干"), "题干");
    // 参考答案与评分细则均留空；用例默认为空。
    await goToStep(user, "reference");
    await goToStep(user, "preview");
    await user.click(screen.getByTestId("authoring-save"));

    const request = await waitFor(() => {
      const found = stub?.requests.find(
        (item) => item.method === "POST" && item.url.pathname === "/api/v1/questions",
      );
      if (!found) throw new Error("尚未发出创建请求");
      return found;
    });
    const body = request.body as Record<string, unknown>;
    // 关键（CHG-0017）：留空时这些受保护键不发送。
    expect(body).not.toHaveProperty("reference_answer");
    expect(body).not.toHaveProperty("reference_answers");
    expect(body).not.toHaveProperty("grading_prompt");
    expect(body).not.toHaveProperty("cases");
    // required 里的四个字段照发（省略语义不适用于它们）。
    expect(body.title).toBe("只有标题");
    expect(body.stem_markdown).toBe("题干");
    expect(body.language).toBe("python");
    expect(body.adapter).toBeDefined();
    expect(await screen.findByText("detail target")).toBeInTheDocument();
  });

  it("保存成功后不再允许重复创建（第二次点保存不会产生第二道题）", async () => {
    stub = installFetchStub(
      baseRoutes([
        {
          method: "POST",
          path: "/api/v1/questions",
          respond: () =>
            jsonResponse(
              questionPublic({
                status: "draft",
                versions: [
                  {
                    question_version_id: NEW_VERSION,
                    version: 1,
                    status: "draft",
                    published_at: "2026-09-15T07:20:00.000Z",
                  },
                ],
              }),
            ),
        },
        {
          path: `/api/v1/question-versions/${NEW_VERSION}`,
          respond: () =>
            jsonResponse(
              questionVersionPublic({
                question_version_id: NEW_VERSION,
                version: 1,
                status: "draft",
                content_digest: SHA_A,
              }),
            ),
        },
      ]),
    );
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);

    await fillCreateForm(user);
    await user.click(screen.getByTestId("authoring-save"));

    // 3.0：保存成功后直接跳到"查看题目"，这一页已经离开，因此不可能再 POST 出第二道题。
    expect(await screen.findByText("detail target")).toBeInTheDocument();
    const posts = stub.requests.filter(
      (item) => item.method === "POST" && item.url.pathname === "/api/v1/questions",
    );
    expect(posts).toHaveLength(1);
  });

  it("填写多档参考解法与 AI 评分细则后可「保存并直接发布」", async () => {
    stub = installFetchStub(
      baseRoutes([
        {
          method: "POST",
          path: "/api/v1/questions",
          respond: () =>
            jsonResponse(
              questionPublic({
                status: "draft",
                versions: [
                  {
                    question_version_id: NEW_VERSION,
                    version: 1,
                    status: "draft",
                    published_at: "2026-09-15T07:20:00.000Z",
                  },
                ],
              }),
            ),
        },
        {
          method: "POST",
          path: `/api/v1/question-versions/${NEW_VERSION}/publish`,
          respond: () =>
            jsonResponse(
              questionVersionPublic({
                question_version_id: NEW_VERSION,
                version: 1,
                status: "published",
              }),
            ),
        },
      ]),
    );
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);

    await selectCourse(user);
    await user.type(screen.getByLabelText("题目标题"), "求和算法");
    await goToStep(user, "stem");
    await user.type(screen.getByLabelText("题干"), "# 求 1..n 的和");
    await goToStep(user, "reference");

    const label0 = screen.getByTestId("reference-tier-label-0");
    await user.clear(label0);
    await user.type(label0, "暴力循环（50 分）");
    await user.type(screen.getByLabelText("参考答案"), "s = 0\nfor i in range(n): s += i");

    await user.click(screen.getByTestId("reference-tier-add"));
    const label1 = screen.getByTestId("reference-tier-label-1");
    await user.clear(label1);
    await user.type(label1, "高阶公式（90 分）");
    await user.type(screen.getByTestId("reference-tier-body-1"), "print(n * (n + 1) // 2)");

    await user.type(
      screen.getByTestId("authoring-grading-prompt"),
      "使用循环暴力解法基准 50 分；使用等差数列公式基准 90 分，按代码风格上下浮动。",
    );
    await goToStep(user, "preview");
    await user.click(screen.getByTestId("authoring-save-publish"));

    const createReq = await waitFor(() => {
      const found = stub?.requests.find(
        (item) => item.method === "POST" && item.url.pathname === "/api/v1/questions",
      );
      if (!found) throw new Error("尚未发出创建请求");
      return found;
    });
    const body = createReq.body as Record<string, unknown>;
    expect(body.reference_answers).toEqual([
      { label: "暴力循环（50 分）", body: "s = 0\nfor i in range(n): s += i" },
      { label: "高阶公式（90 分）", body: "print(n * (n + 1) // 2)" },
    ]);
    expect(body.grading_prompt).toBe(
      "使用循环暴力解法基准 50 分；使用等差数列公式基准 90 分，按代码风格上下浮动。",
    );
    expect(body.cases).toBeUndefined();

    await waitFor(() => {
      const publishReq = stub?.requests.find(
        (item) =>
          item.method === "POST" &&
          item.url.pathname === `/api/v1/question-versions/${NEW_VERSION}/publish`,
      );
      expect(publishReq).toBeDefined();
    });
    expect(await screen.findByText("detail target")).toBeInTheDocument();
  });
});

describe("修改草稿（PATCH /api/v1/questions/{question_id}）", () => {
  it("草稿就地修改：不传 as_new_version，且不发 revision_note", async () => {
    stub = installFetchStub(
      baseRoutes([
        { path: `/api/v1/questions/${QUESTION_ID}`, method: "GET", respond: () => jsonResponse(draftQuestion()) },
        {
          path: `/api/v1/question-versions/${DRAFT_VERSION}`,
          respond: () =>
            jsonResponse(
              questionVersionPublic({
                question_version_id: DRAFT_VERSION,
                version: 1,
                status: "draft",
                max_files: 3,
              }),
            ),
        },
        {
          method: "PATCH",
          path: `/api/v1/questions/${QUESTION_ID}`,
          // CHG-0016：PATCH 返回 `QuestionPublic`（`title`/`tags` 不在版本 DTO 上）。
          respond: () =>
            jsonResponse(
              questionPublic({
                status: "draft",
                versions: [
                  {
                    question_version_id: DRAFT_VERSION,
                    version: 1,
                    status: "draft",
                    published_at: "2026-09-15T07:20:00.000Z",
                  },
                ],
              }),
            ),
        },
      ]),
    );
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(QUESTION_ID);

    // 可读回的字段被预填；受保护字段保持为空并显式说明。
    await waitFor(() => expect(screen.getByLabelText("题目标题")).toHaveValue(questionPublic().title));
    expect(screen.getByLabelText("标签")).toHaveValue("unix");
    await goToStep(user, "reference");
    expect(screen.getByLabelText("参考答案")).toHaveValue("");
    // 草稿就地修改时不显示「版本说明」：它只属于"另存为新版本"那一次写入。
    expect(screen.queryByLabelText("版本说明")).toBeNull();

    await user.type(screen.getByLabelText("参考答案"), "print(2)");
    await goToStep(user, "preview");
    await user.click(screen.getByTestId("authoring-save"));

    const request = await waitFor(() => {
      const found = stub?.requests.find((item) => item.method === "PATCH");
      if (!found) throw new Error("尚未发出修改请求");
      return found;
    });
    expect(request.url.searchParams.get("as_new_version")).toBeNull();
    const body = request.body as Record<string, unknown>;
    expect(body.revision_note).toBeUndefined();
    expect(body.reference_answer).toBe("print(2)");
    // 保存成功后跳到这道题的详情页。
    expect(await screen.findByText("detail target")).toBeInTheDocument();
  });

  it("最新版本已发布：保存为新版本，带 as_new_version=true 与 revision_note", async () => {
    stub = installFetchStub(
      baseRoutes([
        {
          path: `/api/v1/questions/${QUESTION_ID}`,
          method: "GET",
          respond: () => jsonResponse(publishedQuestion()),
        },
        {
          path: `/api/v1/question-versions/${UUID_A}`,
          respond: () =>
            jsonResponse(questionVersionPublic({ question_version_id: UUID_A, version: 2 })),
        },
        {
          method: "PATCH",
          path: `/api/v1/questions/${QUESTION_ID}`,
          // CHG-0016：PATCH 的响应是 `QuestionPublic`（不是版本 DTO）。
          respond: () =>
            jsonResponse(
              questionPublic({
                status: "published",
                versions: [
                  {
                    question_version_id: NEW_VERSION,
                    version: 3,
                    status: "draft",
                    published_at: "2026-09-18T07:20:00.000Z",
                  },
                  { question_version_id: UUID_A, version: 2, status: "published" },
                ],
              }),
            ),
        },
        {
          path: `/api/v1/question-versions/${NEW_VERSION}`,
          respond: () =>
            jsonResponse(
              questionVersionPublic({
                question_version_id: NEW_VERSION,
                version: 3,
                status: "draft",
              }),
            ),
        },
      ]),
    );
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(QUESTION_ID);

    expect(await screen.findByTestId("authoring-version-mode")).toHaveTextContent(
      "另存为一个新版本",
    );
    await goToStep(user, "reference");
    await user.type(await screen.findByLabelText("参考答案"), "print(2)");
    await goToStep(user, "preview");
    await user.type(screen.getByLabelText("版本说明"), "例题的截止时间写错了");
    await user.click(screen.getByTestId("authoring-save"));

    const request = await waitFor(() => {
      const found = stub?.requests.find((item) => item.method === "PATCH");
      if (!found) throw new Error("尚未发出修改请求");
      return found;
    });
    expect(request.url.searchParams.get("as_new_version")).toBe("true");
    expect((request.body as Record<string, unknown>).revision_note).toBe(
      "例题的截止时间写错了",
    );
    // 保存成功后带着**服务端返回的**新版本标识跳到详情页（再取回版本 DTO 渲染发布入口）。
    expect(await screen.findByText("detail target")).toBeInTheDocument();
    const versionRequest = stub.requests.find(
      (item) => item.url.pathname === `/api/v1/question-versions/${NEW_VERSION}`,
    );
    expect(versionRequest).toBeDefined();
  });

  it("修改草稿的审计日志记的是真实版本标识（CHG-0016 的运行时回归）", async () => {
    // 契约此前把 PATCH 的响应声明成版本 DTO，于是 `version.question_version_id` 在运行时
    // 恒为 undefined，而类型检查发现不了。这条用例断言日志里的是**服务端返回的**那个 id。
    const lines: Record<string, unknown>[] = [];
    setLogSink((records) => {
      lines.push(...(records as unknown as Record<string, unknown>[]));
    });
    try {
      stub = installFetchStub(
        baseRoutes([
          {
            path: `/api/v1/questions/${QUESTION_ID}`,
            method: "GET",
            respond: () => jsonResponse(draftQuestion()),
          },
          {
            path: `/api/v1/question-versions/${DRAFT_VERSION}`,
            respond: () =>
              jsonResponse(
                questionVersionPublic({
                  question_version_id: DRAFT_VERSION,
                  version: 1,
                  status: "draft",
                }),
              ),
          },
          {
            method: "PATCH",
            path: `/api/v1/questions/${QUESTION_ID}`,
            respond: () =>
              jsonResponse(
                questionPublic({
                  status: "draft",
                  versions: [
                    {
                      question_version_id: DRAFT_VERSION,
                      version: 1,
                      status: "draft",
                      published_at: "2026-09-18T07:20:00.000Z",
                    },
                  ],
                }),
              ),
          },
        ]),
      );
      const user = userEvent.setup();
      await signIn("teacher1", "pw");
      renderAuthoring(QUESTION_ID);

      await goToStep(user, "reference");
      await user.type(await screen.findByLabelText("参考答案"), "print(2)");
      await goToStep(user, "preview");
      await user.click(screen.getByTestId("authoring-save"));
      await waitFor(() => {
        expect(
          lines.filter((line) => line.event === "question_draft_updated").length,
        ).toBeGreaterThan(0);
      });

      const updateLog = lines.filter((line) => line.event === "question_draft_updated").at(-1);
      expect(updateLog).toBeDefined();
      expect(updateLog?.question_version_id).toBe(DRAFT_VERSION);
      expect(updateLog?.version).toBe(1);
      expect(updateLog?.status).toBe("draft");
      // 审计字段一个都不能是 undefined（这正是旧契约声明造成的症状）。
      expect(Object.values(updateLog ?? {})).not.toContain(undefined);
    } finally {
      setLogSink(null);
    }
  });
});

describe("编辑页读回草稿的多档参考解法与评分细则", () => {
  it("已存的多档参考解法与评分细则会被读回来，可以就地修改并保存", async () => {
    stub = installFetchStub(
      baseRoutes([
        {
          path: `/api/v1/questions/${QUESTION_ID}`,
          method: "GET",
          respond: () => jsonResponse(draftQuestion()),
        },
        {
          path: `/api/v1/question-versions/${DRAFT_VERSION}`,
          respond: () =>
            jsonResponse(
              questionVersionPublic({
                question_version_id: DRAFT_VERSION,
                version: 1,
                status: "draft",
                content_digest: SHA_A,
              }),
            ),
        },
        {
          path: `/api/v1/question-versions/${DRAFT_VERSION}/draft-content`,
          respond: () =>
            jsonResponse({
              reference_answer: "print(2)",
              reference_answers: [
                { label: "基础解法（60 分）", body: "print(2)" },
                { label: "优化解法（95 分）", body: "print(1 + 1)" },
              ],
              grading_prompt: "基础给 60 分，优化给 95 分。",
              cases: [],
            }),
        },
        {
          method: "PATCH",
          path: `/api/v1/questions/${QUESTION_ID}`,
          respond: () => jsonResponse(draftQuestion()),
        },
      ]),
    );
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(QUESTION_ID);

    // 多档参考解法与评分细则都会被读回来。
    await goToStep(user, "reference");
    await waitFor(() =>
      expect(screen.getByLabelText("参考答案")).toHaveValue("print(2)"),
    );
    expect(screen.getByTestId("reference-tier-label-0")).toHaveValue("基础解法（60 分）");
    expect(screen.getByTestId("reference-tier-label-1")).toHaveValue("优化解法（95 分）");
    expect(screen.getByTestId("authoring-grading-prompt")).toHaveValue(
      "基础给 60 分，优化给 95 分。",
    );

    await user.type(screen.getByLabelText("参考答案"), "\n# updated");
    await goToStep(user, "preview");
    await user.click(screen.getByTestId("authoring-save"));

    const request = await waitFor(() => {
      const found = stub?.requests.find((item) => item.method === "PATCH");
      if (!found) throw new Error("尚未发出修改请求");
      return found;
    });
    const body = request.body as Record<string, unknown>;
    expect(body.reference_answers).toEqual([
      { label: "基础解法（60 分）", body: "print(2)\n# updated" },
      { label: "优化解法（95 分）", body: "print(1 + 1)" },
    ]);
    expect(body.grading_prompt).toBe("基础给 60 分，优化给 95 分。");
    expect(body.cases).toBeUndefined();
  });
});

describe("直接发布入口（简化出题流程）", () => {
  it("草稿版本在第 3 步同时提供「保存草稿」和「保存并直接发布」，无需沙箱测试用例核验", async () => {
    stub = installFetchStub(
      baseRoutes([
        {
          path: `/api/v1/questions/${QUESTION_ID}`,
          method: "GET",
          respond: () => jsonResponse(draftQuestion()),
        },
        {
          path: `/api/v1/question-versions/${DRAFT_VERSION}`,
          respond: () =>
            jsonResponse(
              questionVersionPublic({
                question_version_id: DRAFT_VERSION,
                version: 1,
                status: "draft",
                content_digest: SHA_A,
              }),
            ),
        },
      ]),
    );
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(QUESTION_ID);

    await goToStep(user, "preview");
    expect(await screen.findByTestId("authoring-save")).toBeInTheDocument();
    expect(screen.getByTestId("authoring-save-publish")).toBeInTheDocument();
    expect(screen.queryByTestId("reference-verification")).toBeNull();
    expect(screen.queryByTestId("reference-verify")).toBeNull();
  });
});

describe("两类信号（确定性规则 vs 模型建议）", () => {
  it("诊断未命中规则时显示「检查过、无问题」，与「未启用」不是同一句话", async () => {
    stub = installFetchStub(
      baseRoutes([
        {
          path: `/api/v1/questions/${QUESTION_ID}`,
          method: "GET",
          respond: () => jsonResponse(draftQuestion()),
        },
        {
          path: `/api/v1/question-versions/${DRAFT_VERSION}`,
          respond: () =>
            jsonResponse(
              questionVersionPublic({
                question_version_id: DRAFT_VERSION,
                version: 1,
                status: "draft",
              }),
            ),
        },
      ]),
    );
    await signIn("teacher1", "pw");
    renderAuthoring(QUESTION_ID);

    const clean = await screen.findByTestId("diagnostics-clean");
    expect(clean).toHaveTextContent("没发现问题");
    // 「未启用」属于另一张卡（模型辅助）：诊断面板不显示它——两种"空"必须长得不一样。
    expect(screen.queryByTestId("assistance-unavailable")).toBeNull();
    // 辅助面板是另一张卡：在请求之前不显示任何"结果"。
    expect(screen.queryByTestId("assistance-result")).toBeNull();
  });

  it("未配置 provider（409）时显示「未启用」，与「没有建议」区分开", async () => {
    stub = installFetchStub(
      baseRoutes([
        {
          path: `/api/v1/questions/${QUESTION_ID}`,
          method: "GET",
          respond: () => jsonResponse(draftQuestion()),
        },
        {
          path: `/api/v1/question-versions/${DRAFT_VERSION}`,
          respond: () =>
            jsonResponse(
              questionVersionPublic({
                question_version_id: DRAFT_VERSION,
                version: 1,
                status: "draft",
              }),
            ),
        },
        {
          method: "POST",
          path: `/api/v1/questions/${QUESTION_ID}/authoring-assistance`,
          respond: () =>
            problemResponse({
              status: 409,
              title: "Conflict",
              detail: "no model provider is configured",
            }),
        },
      ]),
    );
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(QUESTION_ID);

    await screen.findByTestId("diagnostics-clean");
    await user.click(screen.getByTestId("request-assistance"));

    const unavailable = await screen.findByTestId("assistance-unavailable");
    expect(unavailable).toHaveTextContent("暂未开通");

    expect(screen.queryByTestId("assistance-suggestions")).toBeNull();
  });

  it("有建议时：建议表格与「AI意见仅供参考」一起显示，底部说明已删除", async () => {
    stub = installFetchStub(
      baseRoutes([
        {
          path: `/api/v1/questions/${QUESTION_ID}`,
          method: "GET",
          respond: () => jsonResponse(draftQuestion()),
        },
        {
          path: `/api/v1/question-versions/${DRAFT_VERSION}`,
          respond: () =>
            jsonResponse(
              questionVersionPublic({
                question_version_id: DRAFT_VERSION,
                version: 1,
                status: "draft",
              }),
            ),
        },
        {
          method: "POST",
          path: `/api/v1/questions/${QUESTION_ID}/authoring-assistance`,
          respond: () => jsonResponse(authoringAssistance()),
        },
      ]),
    );
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(QUESTION_ID);

    await screen.findByTestId("diagnostics-clean");
    await user.click(screen.getByTestId("request-assistance"));

    expect(await screen.findByTestId("assistance-suggestions")).toHaveTextContent(
      "题干第 2 段",
    );
    // 底部那两块（生成信息 + 免责声明）已按需求删除，建议本身照旧展示。
    expect(screen.queryByTestId("assistance-provenance")).toBeNull();
    expect(screen.queryByTestId("assistance-disclaimers")).toBeNull();
    expect(screen.getByTestId("authoring-assistance")).toHaveTextContent("AI意见仅供参考");

    const request = stub.requests.find(
      (item) => item.url.pathname === `/api/v1/questions/${QUESTION_ID}/authoring-assistance`,
    );
    expect(request?.body).toEqual({ topics: ["quality"], notes: null });
  });

  it("自查命中时按级别与用例位置展示（只说人话，不显示规则编号）", async () => {
    stub = installFetchStub(
      baseRoutes([
        {
          path: `/api/v1/questions/${QUESTION_ID}/diagnostics`,
          respond: () => jsonResponse(comparisonDiagnostics()),
        },
        {
          path: `/api/v1/questions/${QUESTION_ID}`,
          method: "GET",
          respond: () => jsonResponse(draftQuestion()),
        },
        {
          path: `/api/v1/question-versions/${DRAFT_VERSION}`,
          respond: () =>
            jsonResponse(
              questionVersionPublic({
                question_version_id: DRAFT_VERSION,
                version: 1,
                status: "draft",
              }),
            ),
        },
      ]),
    );
    await signIn("teacher1", "pw");
    renderAuthoring(QUESTION_ID);

    const table = await screen.findByTestId("diagnostics-table");
    expect(within(table).getByText("建议检查")).toBeInTheDocument();
    expect(table).toHaveTextContent("第 2 个用例");
  });
});

async function openAi(user: ReturnType<typeof userEvent.setup>) {
  // AI 出题是独立视图：入口在「题干」步的标题右侧。
  await goToStep(user, "stem");
  await user.click(await screen.findByTestId("authoring-ai"));
  await screen.findByTestId("generation-panel");
}

describe("AI 结构化草稿生成（AI-FLOW-01A）", () => {
  const GENERATION_ID = UUID_A;

  /** 生成相关三个端点：能力、创建、读取/丢弃。 */
  function generationRoutes(
    capabilities: Partial<ReturnType<typeof generationCapabilities>> = {},
    generation = questionDraftGeneration({ generation_id: GENERATION_ID }),
  ): StubbedRoute[] {
    return [
      {
        path: "/api/v1/question-draft-generations/capabilities",
        respond: () => jsonResponse(generationCapabilities(capabilities)),
      },
      {
        method: "POST",
        path: "/api/v1/question-draft-generations",
        respond: () => jsonResponse(generation),
      },
      {
        method: "GET",
        path: `/api/v1/question-draft-generations/${GENERATION_ID}`,
        respond: () => jsonResponse(generation),
      },
      {
        method: "DELETE",
        path: `/api/v1/question-draft-generations/${GENERATION_ID}`,
        respond: () => jsonResponse({}),
      },
    ];
  }

  it("还没选课程时状态标签说「待选择课程」，而不是宣称 AI 不可用", async () => {
    stub = installFetchStub(baseRoutes(aiDraftRoutes()));
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);
    await goToStep(user, "stem");
    await user.click(await screen.findByTestId("authoring-ai"));

    expect(await screen.findByTestId("generation-pill")).toHaveTextContent("待选择课程");
    expect(screen.getByTestId("generation-pill").textContent ?? "").not.toContain("暂不可用");
  });

  it("课程下拉就在 AI 面板里：选完立刻可用，不用滚到下面的基本信息", async () => {
    stub = installFetchStub(baseRoutes(aiDraftRoutes()));
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);
    await goToStep(user, "stem");
    await user.click(await screen.findByTestId("authoring-ai"));

    // 面板内的下拉有自己的标签，避免和「基本信息」里的同名控件互相遮盖。
    await selectCourseInAiPanel(user);

    // 选中后能力查询才会发出；可用时不显示多余绿灯胶囊，只提示还差教学目标。
    await waitFor(() => expect(screen.getByTestId("generation-reason")).toHaveTextContent("请先填写教学目标"));
    expect(screen.queryByTestId("generation-pill")).toBeNull();
    await user.type(screen.getByLabelText("教学目标"), "统计每个单词出现的次数");
    expect(screen.getByTestId("generation-generate")).toBeEnabled();
    // 选完课程后，面板里的"选课"下拉换成了生成表单（同一份状态，不是两份）。
    expect(screen.queryByLabelText("课程选择")).toBeNull();
  });

  it("AI 入口就在标题栏：还没选课程也能看到，点开后有按钮并说明先选课程", async () => {
    stub = installFetchStub(baseRoutes(aiDraftRoutes()));
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);

    // 第一屏（未选课程）就能看到入口，不需要滚到表单底部。
    await goToStep(user, "stem");
    const entry = await screen.findByTestId("authoring-ai");
    expect(entry).toHaveTextContent("AI 出题");

    await user.click(entry);
    // 面板里「生成草稿」始终存在：禁用 + 说明原因，而不是整块消失。
    const generate = await screen.findByTestId("generation-generate");
    expect(generate).toBeDisabled();
    expect(screen.getByTestId("generation-reason")).toHaveTextContent("请先选择课程");
    expect(screen.getByTestId("generation-no-course")).toBeInTheDocument();
  });

  it("没有出题权限时 AI 面板说清楚，不显示技术错误", async () => {
    stub = installFetchStub(
      baseRoutes([
        {
          path: "/api/v1/question-draft-generations/capabilities",
          respond: () =>
            problemResponse({
              status: 403,
              title: "Forbidden",
              detail: "Role or course scope does not permit this operation.",
            }),
        },
      ]),
    );
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);
    await goToStep(user, "stem");
    await user.click(await screen.findByTestId("authoring-ai"));
    await selectCourseInAiPanel(user);

    expect(await screen.findByTestId("generation-forbidden")).toHaveTextContent("没有出题权限");
    expect(screen.getByTestId("generation-generate")).toBeDisabled();
    // 不把服务端原文贴到教师界面上。
    const panel = screen.getByTestId("generation-panel");
    expect(panel.textContent ?? "").not.toContain("Role or course scope");
  });

  it("未配置 provider 时如实显示「未启用」，且生成按钮不可用、不发 POST", async () => {
    stub = installFetchStub(
      baseRoutes(generationRoutes({ provider_status: "unavailable", provider: null, model: null })),
    );
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);
    await selectCourse(user);

    await openAi(user);
    expect(await screen.findByTestId("generation-unavailable")).toHaveTextContent("暂未开通");
    expect(screen.getByTestId("generation-generate")).toBeDisabled();
    expect(
      stub.requests.filter(
        (item) =>
          item.method === "POST" && item.url.pathname === "/api/v1/question-draft-generations",
      ),
    ).toHaveLength(0);
  });

  it("难度是四档下拉（简单/中等/较难/困难），默认中等", async () => {
    stub = installFetchStub(baseRoutes(aiDraftRoutes()));
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);
    await openAi(user);
    await selectCourseInAiPanel(user);

    const select = screen.getByLabelText("难度") as HTMLSelectElement;
    expect(select.tagName).toBe("SELECT");
    expect([...select.options].map((option) => option.value)).toEqual([
      "简单",
      "中等",
      "较难",
      "困难",
    ]);
    expect(select.value).toBe("中等");

    await user.selectOptions(select, "困难");
    expect(select.value).toBe("困难");
  });

  it("显式点击才请求模型：目标为空时按钮禁用，请求体只带公开约束", async () => {
    stub = installFetchStub(baseRoutes(aiDraftRoutes()));
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);
    await openAi(user);
    await selectCourseInAiPanel(user);

    const generate = await screen.findByTestId("generation-generate");
    expect(generate).toBeDisabled(); // 空目标不消耗任何 provider 调用

    await user.type(screen.getByLabelText("教学目标"), "让学生学会读标准输入");
    await user.click(screen.getByTestId("generation-generate"));
    // 生成完成后自动进入第 4 步「预览与发布」。
    expect(await screen.findByTestId("step-preview")).toBeInTheDocument();


    const request = await waitFor(() => {
      const found = stub?.requests.find(
        (item) =>
          item.method === "POST" && item.url.pathname === "/api/v1/question-draft-generations",
      );
      if (!found) throw new Error("尚未发出生成请求");
      return found;
    });
    // course_id 是查询参数；body 里只有目标与约束，没有参考答案、用例或学生数据。
    expect(request.url.searchParams.get("course_id")).toBe(UUID_A);
    const body = request.body as Record<string, unknown>;
    expect(body.learning_objective).toBe("让学生学会读标准输入");
    expect(body.language).toBe("python");
    expect(body.adapter_kind).toBe("stdin");
    // 难度默认「中等」，并且作为参数发给 AI 控制出题复杂度。
    expect(body.difficulty).toBe("中等");
    for (const forbidden of [
      "reference_answer",
      "cases",
      "student_id",
      "source_code",
      "expected_stdout",
    ]) {
      expect(body).not.toHaveProperty(forbidden);
    }
  });

  it("生成后直接进入第 4 步最终预览界面，同时填好学生视角与教师配置", async () => {
    stub = installFetchStub(baseRoutes(aiDraftRoutes()));
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);
    await openAi(user);
    await selectCourseInAiPanel(user);

    await user.type(screen.getByLabelText("教学目标"), "统计行数");
    await user.click(screen.getByTestId("generation-generate"));

    // 自动进入第 4 步「预览与发布」，无需再点一次填入编辑器。
    expect(await screen.findByTestId("step-preview")).toBeInTheDocument();
    expect(screen.getByTestId("preview-student-view")).toHaveTextContent("统计标准输入的行数");
    expect(screen.getByTestId("preview-teacher-config")).toHaveTextContent("sys.stdin");

    // 也可跳回步骤微调（如基本信息、参考答案）。
    await user.click(screen.getByTestId("preview-edit-basic"));
    expect(await screen.findByTestId("step-basic")).toBeInTheDocument();
    expect(screen.getByLabelText("题目标题")).toHaveValue("统计标准输入的行数");
    await goToStep(user, "reference");
    expect(screen.getByLabelText("参考答案")).toHaveValue(
      "import sys\nprint(len(sys.stdin.read().splitlines()))\n",
    );
  });

  it("刷新后用 generation_id 恢复服务端原始候选", async () => {
    stub = installFetchStub(baseRoutes(aiDraftRoutes()));
    await signIn("teacher1", "pw");
    renderAuthoring(null, GENERATION_ID);
    await selectCourse(userEvent.setup());
    await goToStep(userEvent.setup(), "stem");
    await userEvent.setup().click(await screen.findByTestId("authoring-ai"));

    // 面板里带着 URL 上的候选 id：不需要再点一次"生成"。
    expect(await screen.findByTestId("generation-result")).toBeInTheDocument();
    await userEvent.setup().click(screen.getByTestId("ai-back"));
    await goToStep(userEvent.setup(), "basic");
    await waitFor(() =>
      expect(screen.getByLabelText("题目标题")).toHaveValue("统计标准输入的行数"),
    );
    expect(
      stub.requests.filter(
        (item) =>
          item.method === "GET" &&
          item.url.pathname === `/api/v1/question-draft-generations/${GENERATION_ID}`,
      ),
    ).toHaveLength(1);
  });

  it("丢弃候选需要确认，确认后调用 DELETE", async () => {
    stub = installFetchStub(baseRoutes(aiDraftRoutes()));
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null, GENERATION_ID);
    await selectCourse(user);
    await goToStep(user, "stem");
    await user.click(await screen.findByTestId("authoring-ai"));

    await user.click(await screen.findByTestId("generation-discard"));
    // 关闭预览不等于删除：必须再确认一次。
    expect(await screen.findByText("丢弃这份 AI 草稿？")).toBeInTheDocument();
    await user.click(screen.getByTestId("generation-discard-confirm"));

    await waitFor(() => {
      const deleted = stub?.requests.find((item) => item.method === "DELETE");
      expect(deleted?.url.pathname).toBe(
        `/api/v1/question-draft-generations/${GENERATION_ID}`,
      );
    });
  });

  it("预算用尽（429）时显示可重试说明，而不是把异常当成成功", async () => {
    stub = installFetchStub(
      baseRoutes([
        {
          path: "/api/v1/question-draft-generations/capabilities",
          respond: () => jsonResponse(generationCapabilities({ requests_remaining: 0 })),
        },
        {
          method: "POST",
          path: "/api/v1/question-draft-generations",
          respond: () =>
            problemResponse({
              status: 429,
              title: "Too Many Requests",
              detail: "generation budget exhausted; the window frees up in 600 seconds",
            }),
        },
      ]),
    );
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);
    await openAi(user);
    await selectCourseInAiPanel(user);

    await user.type(await screen.findByLabelText("教学目标"), "生成一道题");
    await user.click(screen.getByTestId("generation-generate"));

    const banner = await screen.findByTestId("generation-budget-exhausted");
    expect(banner).toHaveTextContent("稍后再试");
    expect(screen.queryByTestId("generation-result")).toBeNull();
  });
});

describe("出题页的可见性前提", () => {  it("编辑页会取最新版本以决定「就地改」还是「新建版本」", async () => {
    stub = installFetchStub(
      baseRoutes([
        {
          path: `/api/v1/questions/${QUESTION_ID}`,
          method: "GET",
          respond: () => jsonResponse(draftQuestion()),
        },
        {
          path: `/api/v1/question-versions/${DRAFT_VERSION}`,
          respond: () =>
            jsonResponse(
              questionVersionPublic({
                question_version_id: DRAFT_VERSION,
                version: 1,
                status: "draft",
                max_total_bytes: 4096,
              }),
            ),
        },
      ]),
    );
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(QUESTION_ID);

    await waitFor(() =>
      expect(screen.getByLabelText("题目标题")).toHaveValue(questionPublic().title),
    );
    await goToStep(user, "reference");
    await openRuntimeConfig(user);
    expect(screen.getByLabelText("文件总大小上限")).toHaveValue("4096");
    const versionRequest = stub.requests.find((item) =>
      item.url.pathname.startsWith("/api/v1/question-versions/"),
    );
    expect(versionRequest?.url.pathname).toBe(`/api/v1/question-versions/${DRAFT_VERSION}`);
  });
});

/** 生成相关端点（能力 / 创建 / 读取 / 丢弃）：这个 describe 之外也需要一份。 */
function aiDraftRoutes(): StubbedRoute[] {
  const generation = questionDraftGeneration({ generation_id: UUID_A });
  return [
    {
      path: "/api/v1/question-draft-generations/capabilities",
      respond: () => jsonResponse(generationCapabilities()),
    },
    {
      method: "POST",
      path: "/api/v1/question-draft-generations",
      respond: () => jsonResponse(generation),
    },
    {
      method: "GET",
      path: `/api/v1/question-draft-generations/${UUID_A}`,
      respond: () => jsonResponse(generation),
    },
    {
      method: "DELETE",
      path: `/api/v1/question-draft-generations/${UUID_A}`,
      respond: () => jsonResponse({}),
    },
  ];
}

describe("AI 出题精简文案：清理内部说明，直接进入预览", () => {
  it("不再显示冗余的可用绿灯、保留时间、全局横幅与悬浮说明", async () => {
    stub = installFetchStub(baseRoutes(aiDraftRoutes()));
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);
    await openAi(user);
    await selectCourseInAiPanel(user);

    expect(screen.queryByTestId("generation-pill")).toBeNull();
    expect(screen.queryByTestId("generation-hint-generate")).toBeNull();

    await user.type(screen.getByLabelText("教学目标"), "统计行数");
    await user.click(screen.getByTestId("generation-generate"));

    expect(await screen.findByTestId("step-preview")).toBeInTheDocument();
    expect(screen.queryByTestId("generation-global-notice")).toBeNull();
    expect(screen.queryByTestId("generation-expiry")).toBeNull();

    // 三个动作按钮必须落在**同一个** flex 行里（同一个父节点），否则会出现高低错位
    // （曾被 `.wizard__save` 的 12px 上边距顶偏）。
    const row = screen.getByTestId("step-save");
    expect(row.className).toContain("preview-actions");
    const back = screen.getByTestId("preview-back-to-ai");
    expect(back.parentElement).toBe(row);
    expect(screen.getByTestId("authoring-save").parentElement).toBe(row);
    expect(screen.getByTestId("authoring-save-publish").parentElement).toBe(row);
  });
});

describe("另存为新版本：从原题完整内容开始（不是一张空白表单）", () => {
  it("打开编辑页就带出已发布版本的多档参考解法与评分细则，保存时提交并新建版本", async () => {
    stub = installFetchStub(
      baseRoutes([
        {
          path: `/api/v1/questions/${QUESTION_ID}`,
          method: "GET",
          respond: () => jsonResponse(publishedQuestion()),
        },
        {
          path: `/api/v1/question-versions/${UUID_A}`,
          method: "GET",
          respond: () =>
            jsonResponse(
              questionVersionPublic({
                question_version_id: UUID_A,
                version: 2,
                status: "published",
                content_digest: SHA_A,
              }),
            ),
        },
        {
          path: `/api/v1/question-versions/${UUID_A}/draft-content`,
          method: "GET",
          respond: () =>
            jsonResponse({
              reference_answer: "print(42)",
              reference_answers: [
                { label: "暴力写法（60 分）", body: "print(42)" },
                { label: "高阶写法（95 分）", body: "print(6 * 7)" },
              ],
              grading_prompt: "暴力给 60 分，数学化简给 95 分。",
              cases: [],
            }),
        },
        {
          method: "PATCH",
          path: `/api/v1/questions/${QUESTION_ID}`,
          respond: () => jsonResponse(publishedQuestion()),
        },
      ]),
    );
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(QUESTION_ID);

    // 多档参考解法与评分细则从原题带出来，不是空的。
    await goToStep(user, "reference");
    await waitFor(() =>
      expect(screen.getByLabelText("参考答案")).toHaveValue("print(42)"),
    );
    expect(screen.getByTestId("reference-tier-label-0")).toHaveValue("暴力写法（60 分）");
    expect(screen.getByTestId("reference-tier-body-1")).toHaveValue("print(6 * 7)");
    expect(screen.getByTestId("authoring-grading-prompt")).toHaveValue(
      "暴力给 60 分，数学化简给 95 分。",
    );

    await goToStep(user, "preview");
    const note = screen.getByLabelText("版本说明");
    expect(note).toHaveValue("");
    await user.type(note, "补充更高阶解法的评分细则");
    await user.click(screen.getByTestId("authoring-save"));

    const request = await waitFor(() => {
      const found = stub?.requests.find((item) => item.method === "PATCH");
      if (!found) throw new Error("还没有发出保存请求");
      return found;
    });
    // 保存走 as_new_version：新版本号由服务端 +1，旧版本不动。
    expect(request.url.searchParams.get("as_new_version")).toBe("true");
    const body = request.body as Record<string, unknown>;
    expect(body.reference_answers).toEqual([
      { label: "暴力写法（60 分）", body: "print(42)" },
      { label: "高阶写法（95 分）", body: "print(6 * 7)" },
    ]);
    expect(body.grading_prompt).toBe("暴力给 60 分，数学化简给 95 分。");
    expect(body.cases).toBeUndefined();
  });
});

describe("多档参考解法编辑", () => {
  it("支持新增与删除档位，只剩最后一档时不展示删除按钮", async () => {
    stub = installFetchStub(baseRoutes());
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);

    await goToStep(user, "reference");
    expect(screen.getByTestId("reference-tier-0")).toBeInTheDocument();
    expect(screen.queryByTestId("reference-tier-remove-0")).toBeNull();

    await user.click(screen.getByTestId("reference-tier-add"));
    expect(screen.getByTestId("reference-tier-1")).toBeInTheDocument();
    expect(screen.getByTestId("reference-tier-remove-0")).toBeInTheDocument();
    expect(screen.getByTestId("reference-tier-remove-1")).toBeInTheDocument();

    await user.click(screen.getByTestId("reference-tier-remove-1"));
    expect(screen.queryByTestId("reference-tier-1")).toBeNull();
    expect(screen.queryByTestId("reference-tier-remove-0")).toBeNull();
  });
});

describe("AI 出题表单：三处文案与折叠改造", () => {
  it("教学目标上方不再有灰色说明，用例数目改名，补充要求默认收起", async () => {
    stub = installFetchStub(baseRoutes(aiDraftRoutes()));
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);
    await openAi(user);
    await selectCourseInAiPanel(user);

    // 1) 那句"想让学生学会什么"已删除（输入框占位文字不变）。
    expect(screen.queryByText("想让学生学会什么")).toBeNull();
    expect(screen.getByLabelText("教学目标")).toBeInTheDocument();
    expect(screen.getByPlaceholderText(/统计每个单词出现的次数/)).toBeInTheDocument();

    // 2) 用例数目已移除，改为题目语言与参考解法档数。
    expect(screen.queryByText("用例数目")).toBeNull();
    expect(screen.getByLabelText("题目语言")).toBeInTheDocument();
    expect(screen.getByLabelText("参考解法档数")).toBeInTheDocument();

    // 3) 高级补充要求：默认收起，点开才出现输入框；占位提示保留。
    const details = screen.getByTestId("generation-advanced");
    // jsdom 不实现 <details> 的折叠渲染，所以断言的是它的 open 状态（真实浏览器据此收起内容）。
    expect(details).not.toHaveAttribute("open");
    expect(screen.getByText("高级补充要求")).toBeInTheDocument();
    // 占位提示仍在（收起状态下浏览器不渲染，但节点保留）。
    expect(screen.getByPlaceholderText(/只允许使用标准库/)).toBeInTheDocument();

    await user.click(screen.getByText("高级补充要求"));
    expect(details).toHaveAttribute("open");
  });
});

describe("AI 出题页课程选择区域", () => {
  it("标签是「课程选择」，且下方不再有那句提示", async () => {
    stub = installFetchStub(baseRoutes(aiDraftRoutes()));
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);
    await openAi(user);

    // 标签改名（用新名字仍能找到下拉）。
    expect(await screen.findByLabelText("课程选择")).toBeInTheDocument();
    expect(screen.queryByLabelText("这道题出给哪门课")).toBeNull();
    // 旧提示已删除。
    expect(screen.queryByText("选好课程后就可以生成草稿。")).toBeNull();
  });
});

describe("统一 AI 逻辑评分流程（Python 与 Unix 题目共用）", () => {
  function createRoutes(): StubbedRoute[] {
    return [
      {
        method: "POST",
        path: "/api/v1/questions",
        respond: () =>
          jsonResponse(
            questionPublic({
              status: "draft",
              versions: [
                {
                  question_version_id: NEW_VERSION,
                  version: 1,
                  status: "draft",
                  published_at: "2026-09-15T07:20:00.000Z",
                },
              ],
            }),
          ),
      },
      {
        path: `/api/v1/question-versions/${NEW_VERSION}`,
        respond: () =>
          jsonResponse(
            questionVersionPublic({
              question_version_id: NEW_VERSION,
              version: 1,
              status: "draft",
              content_digest: SHA_A,
            }),
          ),
      },
    ];
  }

  it("Unix（Bash）题目无需配置测试用例或比对策略，直接保存多档参考解法与 AI 评分细则", async () => {
    stub = installFetchStub(baseRoutes(createRoutes()));
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);

    await selectCourse(user);
    await user.type(screen.getByLabelText("题目标题"), "日志统计脚本");
    await user.selectOptions(screen.getByLabelText("语言"), "bash");
    await goToStep(user, "stem");
    await user.type(screen.getByLabelText("题干"), "统计 access.log 中状态码 500 的请求数。");
    await goToStep(user, "reference");
    await user.type(screen.getByLabelText("参考答案"), "grep -c ' 500 ' access.log");
    await user.type(
      screen.getByTestId("authoring-grading-prompt"),
      "使用 grep | wc -l 得 70 分；直接使用 grep -c 或 awk 单遍扫描得 90 分。",
    );
    await goToStep(user, "preview");
    await user.click(screen.getByTestId("authoring-save"));

    const request = await waitFor(() => {
      const found = stub?.requests.find(
        (item) => item.method === "POST" && item.url.pathname === "/api/v1/questions",
      );
      if (!found) throw new Error("尚未发出保存请求");
      return found;
    });
    const body = request.body as Record<string, unknown>;
    expect(body.language).toBe("bash");
    expect(body.reference_answers).toEqual([
      { label: "标准参考答案", body: "grep -c ' 500 ' access.log" },
    ]);
    expect(body.grading_prompt).toBe(
      "使用 grep | wc -l 得 70 分；直接使用 grep -c 或 awk 单遍扫描得 90 分。",
    );
    expect(body.cases).toBeUndefined();
  });
});

describe("另存为新版本：课程是下拉选择器", () => {
  it("回填原课程、可输入筛选，换课后保存会带上 course_id", async () => {
    stub = installFetchStub(
      baseRoutes([
        {
          path: "/api/v1/courses",
          respond: () =>
            jsonResponse(
              coursePage([
                courseSummary({ course_id: UUID_B, course_code: "OS-2026", title: "操作系统" }),
                courseSummary({ course_id: UUID_C, course_code: "DB-2026", title: "数据库" }),
              ]),
            ),
        },
        {
          path: `/api/v1/questions/${QUESTION_ID}`,
          method: "GET",
          respond: () => jsonResponse(publishedQuestion()),
        },
        {
          path: `/api/v1/question-versions/${UUID_A}`,
          method: "GET",
          respond: () =>
            jsonResponse(
              questionVersionPublic({
                question_version_id: UUID_A,
                version: 2,
                status: "published",
                content_digest: SHA_A,
              }),
            ),
        },
        {
          path: `/api/v1/question-versions/${UUID_A}/draft-content`,
          method: "GET",
          respond: () =>
            jsonResponse({
              reference_answer: "print(1)",
              reference_answers: [{ label: "主解", body: "print(1)" }],
              grading_prompt: null,
              cases: [],
            }),
        },
        {
          method: "PATCH",
          path: `/api/v1/questions/${QUESTION_ID}`,
          respond: () => jsonResponse(publishedQuestion()),
        },
      ]),
    );
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(QUESTION_ID);

    // 1) 课程是**下拉**而不是只读文本，且回填原题课程。
    const select = (await screen.findByTestId("authoring-course")) as HTMLSelectElement;
    expect(select.tagName).toBe("SELECT");
    // 原题课程是异步取回来的，回填要等它到。
    await waitFor(() => expect(select.value).toBe(UUID_B));
    expect(screen.queryByTestId("authoring-course-readonly")).toBeNull();

    // 2) 支持输入筛选：打开菜单后出现筛选框，输入只留下匹配项。
    await user.click(select);
    const filter = await screen.findByTestId("combo-filter");
    await user.type(filter, "数据");
    expect(await screen.findByRole("button", { name: /数据库/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /操作系统/ })).toBeNull();

    // 3) 换到另一门课后保存：PATCH 带上新课程（另存为新版本）。
    await user.selectOptions(select, UUID_C);
    expect(select.value).toBe(UUID_C);

    await goToStep(user, "preview");
    await user.type(screen.getByLabelText("版本说明"), "把题挪到数据库课");
    await user.click(screen.getByTestId("authoring-save"));

    const request = await waitFor(() => {
      const found = stub?.requests.find((item) => item.method === "PATCH");
      if (!found) throw new Error("还没有发出保存请求");
      return found;
    });
    expect(request.url.searchParams.get("as_new_version")).toBe("true");
    expect(request.url.searchParams.get("course_id")).toBe(UUID_C);
  });
});

describe("另存为新版本：题目标题可以换行、可以定位光标", () => {
  it("标题是同一个可换行文本域，长标题完整保留，换行折成空格", async () => {
    stub = installFetchStub(
      baseRoutes([
        {
          path: `/api/v1/questions/${QUESTION_ID}`,
          method: "GET",
          respond: () => jsonResponse(publishedQuestion()),
        },
        {
          path: `/api/v1/question-versions/${UUID_A}`,
          method: "GET",
          respond: () =>
            jsonResponse(
              questionVersionPublic({
                question_version_id: UUID_A,
                version: 2,
                status: "published",
                content_digest: SHA_A,
              }),
            ),
        },
        {
          path: `/api/v1/question-versions/${UUID_A}/draft-content`,
          method: "GET",
          respond: () =>
            jsonResponse({
              reference_answer: "print(1)",
              reference_answers: [],
              grading_prompt: null,
              cases: [],
            }),
        },
      ]),
    );
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(QUESTION_ID);

    // 与新建题目共用同一个控件：会折行的文本域，而不是单行 input / 只读覆盖层。
    const title = (await screen.findByTestId("authoring-title")) as HTMLTextAreaElement;
    expect(title.tagName).toBe("TEXTAREA");
    expect(title.readOnly).toBe(false);
    expect(title.className).toContain("title-input");

    // 长标题（一整句作业要求）能完整保留，不被截断。
    // 原题内容异步回来后才填进标题，先等它落定。
    await waitFor(() => expect(title.value).not.toBe(""));
    const before = title.value;
    const longTitle = "使用 shell 脚本编程计算并打印 2 至 100 内的非素数";
    await user.type(title, longTitle);
    expect(title.value).toBe(before + longTitle);

    // 光标可以自由定位（方向键/Home/End 的前提是控件不是只读覆盖层）。
    title.setSelectionRange(3, 3);
    expect(title.selectionStart).toBe(3);

    // 换行折成空格：标题仍是单行语义，粘贴多行不会带进换行。
    await user.type(title, "{enter}继续");
    expect(title.value).toBe(`${before}${longTitle} 继续`);
  });
});

describe("AI 出题双轨 1+10 用例与直接发布闭环", () => {
  it("AI 生成 1 个公开示例 + 10 个隐藏用例后写入编辑器，可直接保存并发布；选 07 课自动切到 bash", async () => {
    const dualCases = [
      {
        name: "公开示例",
        ordinal: 0,
        weight: 10,
        visible_to_student: true,
        stdin: "3 + 5\n",
        args: [],
        expected_stdout: "8\n",
        expected_exit_code: 0,
      },
      ...Array.from({ length: 10 }, (_item, index) => ({
        name: `隐藏用例 ${index + 1}`,
        ordinal: index + 1,
        weight: 9,
        visible_to_student: false,
        stdin: `${index + 1} + 2\n`,
        args: [],
        expected_stdout: `${index + 3}\n`,
        expected_exit_code: 0,
      })),
    ];
    const fullGeneration = questionDraftGeneration({
      generation_id: UUID_A,
      status: "ready",
      warnings: [],
      proposal: {
        title: "四则运算",
        stem_markdown: "输入表达式，输出结果。",
        language: "bash",
        adapter_kind: "stdin",
        tags: ["bash", "stdin"],
        reference_answer: "read a op b\necho $((a + b))",
        reference_answers: [
          { label: "解法一：算术展开", body: "read a op b\necho $((a + b))" },
          { label: "解法二：expr/awk", body: "awk '{print $1 + $3}'" },
        ],
        grading_prompt: "权重：用例 60% + AI 40%\n1. 正确完成四则运算。",
        adapter: {
          expect_exit_code: 0,
          comparison: { stdout: "ignore_trailing_whitespace", stderr: "ignored" },
        },
        cases: dualCases,
      },
    });

    stub = installFetchStub(
      baseRoutes([
        {
          path: "/api/v1/courses",
          respond: () =>
            jsonResponse(
              coursePage([
                courseSummary({ course_id: UUID_A, course_code: "07", title: "Unix操作系统作业" }),
              ]),
            ),
        },
        {
          path: "/api/v1/question-draft-generations/capabilities",
          respond: () => jsonResponse(generationCapabilities()),
        },
        {
          method: "POST",
          path: "/api/v1/question-draft-generations",
          respond: () => jsonResponse(fullGeneration),
        },
        {
          method: "GET",
          path: `/api/v1/question-draft-generations/${UUID_A}`,
          respond: () => jsonResponse(fullGeneration),
        },
        {
          method: "POST",
          path: "/api/v1/questions",
          respond: () =>
            jsonResponse(
              questionPublic({
                status: "draft",
                versions: [
                  {
                    question_version_id: NEW_VERSION,
                    version: 1,
                    status: "draft",
                    published_at: null,
                  },
                ],
              }),
            ),
        },
        {
          method: "POST",
          path: `/api/v1/question-versions/${NEW_VERSION}/publish`,
          respond: () =>
            jsonResponse(
              questionVersionPublic({
                question_version_id: NEW_VERSION,
                version: 1,
                status: "published",
              }),
            ),
        },
      ]),
    );

    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);
    await openAi(user);
    await selectCourseInAiPanel(user);

    // 选了 07 课程后，AI 面板的题目语言自动切为 bash。
    expect(screen.getByLabelText("题目语言")).toHaveValue("bash");

    await user.type(screen.getByLabelText("教学目标"), "编写 Shell 加法器");
    await user.click(screen.getByTestId("generation-generate"));

    expect(await screen.findByTestId("step-preview")).toBeInTheDocument();
    expect(screen.getByTestId("preview-cases-summary")).toHaveTextContent(
      "共 11 个（1 个公开示例 + 10 个隐藏评测用例）",
    );
    expect(screen.queryByTestId("preview-cases-incomplete")).toBeNull();

    await user.click(screen.getByTestId("authoring-save-publish"));

    const createReq = await waitFor(() => {
      const found = stub?.requests.find(
        (item) => item.method === "POST" && item.url.pathname === "/api/v1/questions",
      );
      if (!found) throw new Error("尚未发出创建题目请求");
      return found;
    });
    const body = createReq.body as {
      language: string;
      cases: Array<{ visible_to_student: boolean; expected_stdout: string | null }>;
    };
    expect(body.language).toBe("bash");
    expect(body.cases).toHaveLength(11);
    expect(body.cases.filter((c) => c.visible_to_student)).toHaveLength(1);
    expect(body.cases.filter((c) => !c.visible_to_student)).toHaveLength(10);
    expect(body.cases.every((c) => (c.expected_stdout ?? "").length > 0)).toBe(true);

    const publishReq = await waitFor(() => {
      const found = stub?.requests.find(
        (item) =>
          item.method === "POST" &&
          item.url.pathname === `/api/v1/question-versions/${NEW_VERSION}/publish`,
      );
      if (!found) throw new Error("尚未发出发布请求");
      return found;
    });
    expect(publishReq).toBeDefined();
    expect(await screen.findByText("detail target")).toBeInTheDocument();
  });
});

describe("刷新恢复本地草稿", () => {
  it("新建题目填写后未保存，刷新（重新挂载）仍保留课程、步骤、标题与题干；放弃或保存后清理", async () => {
    stub = installFetchStub(
      baseRoutes([
        {
          method: "POST",
          path: "/api/v1/questions",
          respond: () => jsonResponse(draftQuestion(), 201),
        },
      ]),
    );
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    const first = renderAuthoring(null);

    await selectCourse(user);
    await user.type(screen.getByLabelText("题目标题"), "未保存的新题标题");
    await goToStep(user, "stem");
    await user.type(screen.getByLabelText("题干"), "# 未保存题干");

    // 模拟浏览器刷新前触发的 pagehide 同步落盘并重新挂载页面。
    window.dispatchEvent(new Event("pagehide"));
    first.unmount();

    renderAuthoring(null);
    expect(await screen.findByTestId("authoring-local-draft-restored")).toBeInTheDocument();
    expect(await screen.findByTestId("step-stem")).toBeInTheDocument();
    expect(screen.getByLabelText("题干")).toHaveValue("# 未保存题干");

    await goToStep(user, "basic");
    expect(screen.getByLabelText("题目标题")).toHaveValue("未保存的新题标题");
    expect(screen.getByLabelText("课程")).toHaveValue(UUID_A);

    // 点「放弃本地草稿」后回到干净状态并移除本地草稿。
    await user.click(screen.getByTestId("authoring-discard-local-draft"));
    expect(screen.queryByTestId("authoring-local-draft-restored")).toBeNull();
    expect(screen.getByLabelText("题目标题")).toHaveValue("");

    // 再次填写、刷新并提交保存：保存成功后本地草稿被清空。
    await selectCourse(user);
    await user.type(screen.getByLabelText("题目标题"), "提交清空测试");
    await goToStep(user, "stem");
    await user.type(screen.getByLabelText("题干"), "题干正文");
    await goToStep(user, "preview");
    await user.click(screen.getByTestId("authoring-save"));
    expect(await screen.findByText("detail target")).toBeInTheDocument();

    const third = renderAuthoring(null);
    expect(await screen.findByTestId("step-basic")).toBeInTheDocument();
    expect(screen.queryByTestId("authoring-local-draft-restored")).toBeNull();
    third.unmount();
  });

  it("编辑既有题目修改后未保存，刷新恢复修改内容而不丢失服务端基线", async () => {
    stub = installFetchStub(
      baseRoutes([
        {
          method: "GET",
          path: `/api/v1/questions/${QUESTION_ID}`,
          respond: () => jsonResponse(draftQuestion()),
        },
        {
          path: `/api/v1/question-versions/${DRAFT_VERSION}`,
          respond: () =>
            jsonResponse(
              questionVersionPublic({
                question_version_id: DRAFT_VERSION,
                version: 1,
                status: "draft",
                content_digest: SHA_A,
              }),
            ),
        },
        {
          path: `/api/v1/question-versions/${DRAFT_VERSION}/draft-content`,
          respond: () =>
            jsonResponse({
              reference_answer: "print(2)",
              reference_answers: [{ label: "标准解法", body: "print(2)" }],
              grading_prompt: "",
              cases: [],
            }),
        },
      ]),
    );
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    const first = renderAuthoring(QUESTION_ID);

    const titleBox = await screen.findByTestId("authoring-title");
    await waitFor(() => expect(titleBox).toHaveValue("统计文件行数"));
    await user.clear(titleBox);
    await user.type(titleBox, "改了一半的标题");

    window.dispatchEvent(new Event("pagehide"));
    first.unmount();

    renderAuthoring(QUESTION_ID);
    expect(await screen.findByTestId("authoring-local-draft-restored")).toBeInTheDocument();
    expect(await screen.findByTestId("authoring-title")).toHaveValue("改了一半的标题");
  });
});

describe("题干 LaTeX 公式编辑与实时预览", () => {
  it("输入 Markdown 与行内/块级 LaTeX 公式时在预览区实时渲染 KaTeX", async () => {
    stub = installFetchStub(baseRoutes());
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);

    await goToStep(user, "stem");
    const stemInput = screen.getByLabelText("题干");
    await user.type(stemInput, "已知 $E = mc^2$，求：\n\n$$\\frac{a}{b}$$");

    const preview = await screen.findByTestId("authoring-preview-stem");
    const inlineMath = preview.querySelector('[data-testid="math-inline"]');
    const blockMath = preview.querySelector('[data-testid="math-block"]');
    expect(inlineMath).not.toBeNull();
    expect(blockMath).not.toBeNull();
    expect(preview.querySelectorAll(".katex").length).toBeGreaterThanOrEqual(2);
  });

  it("点击行内公式与块级公式快捷按钮可插入公式模板并包裹选中文本", async () => {
    stub = installFetchStub(baseRoutes());
    const user = userEvent.setup();
    await signIn("teacher1", "pw");
    renderAuthoring(null);

    await goToStep(user, "stem");
    const stemInput = screen.getByLabelText("题干") as HTMLTextAreaElement;

    // 1. 光标处无选中文本时，点击「行内公式」插入 `$x^2$` 并选中 `x^2`。
    await user.click(screen.getByTestId("insert-inline-math"));
    expect(stemInput.value).toBe("$x^2$");
    expect(stemInput.selectionStart).toBe(1);
    expect(stemInput.selectionEnd).toBe(4);
    expect(document.activeElement).toBe(stemInput);

    let preview = await screen.findByTestId("authoring-preview-stem");
    expect(preview.querySelector('[data-testid="math-inline"] .katex')).not.toBeNull();

    // 2. 选中一段文字后点击「行内公式」，将其包裹在 `$...$` 中。
    await user.clear(stemInput);
    await user.type(stemInput, "a + b");
    stemInput.setSelectionRange(0, 5);
    await user.click(screen.getByTestId("insert-inline-math"));
    expect(stemInput.value).toBe("$a + b$");
    expect(stemInput.selectionStart).toBe(1);
    expect(stemInput.selectionEnd).toBe(6);

    // 3. 光标在末尾点击「块级公式」，插入独立公式块模板并更新预览。
    stemInput.setSelectionRange(stemInput.value.length, stemInput.value.length);
    await user.click(screen.getByTestId("insert-block-math"));
    expect(stemInput.value).toBe("$a + b$\n$$\n\\sum_{i=1}^{n} i\n$$\n");
    preview = await screen.findByTestId("authoring-preview-stem");
    expect(preview.querySelector('[data-testid="math-inline"] .katex')).not.toBeNull();
    expect(preview.querySelector('[data-testid="math-block"] .katex')).not.toBeNull();

    // 4. 选中一段文字后点击「块级公式」，将其包裹在 `\n$$\n...\n$$\n` 中。
    await user.clear(stemInput);
    await user.type(stemInput, "E = mc^2");
    stemInput.setSelectionRange(0, 8);
    await user.click(screen.getByTestId("insert-block-math"));
    expect(stemInput.value).toBe("\n$$\nE = mc^2\n$$\n");
    expect(stemInput.selectionStart).toBe(4);
    expect(stemInput.selectionEnd).toBe(12);
    expect(document.activeElement).toBe(stemInput);
  });
});
