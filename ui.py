"""
KRR-A17: Warehouse Planner — Streamlit UI (Updated)
Run with:  streamlit run ui.py

Tabs:
  1. Planner — original vs alternative plan with multi-cell blocking
  2. Mid-Execution Simulation — history-based, audience-driven multi-block replanning
  3. Knowledge Base — facts, goal, STRIPS schemas
  4. 15 Automated Tests — PASS/FAIL dashboard
"""
import streamlit as st
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.patches import FancyArrowPatch
import pandas as pd
import warehouse_planner as wp
import tests as test_module


# ---------------------------------------------------------------------
# PAGE CONFIG
# ---------------------------------------------------------------------
st.set_page_config(
    page_title="KRR-A17 Warehouse Planner",
    page_icon="🤖",
    layout="wide",
)


# ---------------------------------------------------------------------
# COLORS & HELPERS
# ---------------------------------------------------------------------
COLORS = {
    "E": "#4CAF50",   # green  - entrance
    "S": "#2196F3",   # blue   - shelf
    "D": "#FFC107",   # gold   - delivery
    "X": "#F44336",   # red    - blocked
    ".": "#F5F5F5",   # light  - free space
}


def parse_action(action_str):
    """'move(loc_0_0,loc_0_1)' -> ('move', ['loc_0_0', 'loc_0_1'])."""
    name = str(action_str)
    kind = name.split("(")[0]
    inner = name[name.index("(") + 1: name.rindex(")")]
    parts = [p.strip() for p in inner.split(",")]
    return kind, parts


def action_to_cells(action_str):
    """Return ((r1,c1),(r2,c2)) for move actions, else None."""
    kind, parts = parse_action(action_str)
    if kind == "move":
        return wp.parse_location_name(parts[0]), wp.parse_location_name(parts[1])
    return None


def extract_robot_pos(state):
    for fact in state:
        if fact.startswith("robot_at("):
            return wp.parse_location_name(fact[len("robot_at("):-1])
    return None


def extract_item_pos(state):
    for fact in state:
        if fact.startswith("item_at(item1,"):
            return wp.parse_location_name(fact[len("item_at(item1,"):-1])
    return None


def draw_grid(blocked_cells=None, path=None, robot_pos=None, item_pos=None,
              title="Warehouse Grid"):
    """Draw the 4x4 warehouse grid with optional path overlay."""
    blocked_cells = blocked_cells or set()
    fig, ax = plt.subplots(figsize=(6, 6))

    for r in range(wp.NUM_ROWS):
        for c in range(wp.NUM_COLS):
            cell = wp.cell_type(r, c)
            color = COLORS.get(cell, "#FFFFFF")
            if (r, c) in blocked_cells:
                color = COLORS["X"]
            rect = patches.Rectangle(
                (c, wp.NUM_ROWS - r - 1), 1, 1,
                linewidth=2, edgecolor="#333", facecolor=color
            )
            ax.add_patch(rect)
            ax.text(
                c + 0.5, wp.NUM_ROWS - r - 0.5, cell,
                ha="center", va="center", fontsize=18, fontweight="bold",
                color="white" if color != "#F5F5F5" else "#333"
            )

    if path:
        step_num = 1
        for action in path:
            cells = action_to_cells(action)
            if cells:
                (r1, c1), (r2, c2) = cells
                start = (c1 + 0.5, wp.NUM_ROWS - r1 - 0.5)
                end = (c2 + 0.5, wp.NUM_ROWS - r2 - 0.5)
                arrow = FancyArrowPatch(
                    start, end, arrowstyle="-|>", mutation_scale=20,
                    color="#7B1FA2", linewidth=2.5
                )
                ax.add_patch(arrow)
                mid = ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
                ax.text(
                    mid[0], mid[1], str(step_num),
                    ha="center", va="center", fontsize=10, color="white",
                    bbox=dict(boxstyle="circle,pad=0.2", fc="#7B1FA2", ec="none")
                )
            step_num += 1

    if robot_pos:
        r, c = robot_pos
        ax.text(c + 0.5, wp.NUM_ROWS - r - 0.5, "R",
                ha="center", va="center", fontsize=22,
                fontweight="bold", color="#212121")

    if item_pos:
        r, c = item_pos
        ax.text(c + 0.8, wp.NUM_ROWS - r - 0.15, "I",
                ha="center", va="center", fontsize=14,
                fontweight="bold", color="#E65100")

    ax.set_xlim(0, wp.NUM_COLS)
    ax.set_ylim(0, wp.NUM_ROWS)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_aspect("equal")
    ax.set_title(title, fontsize=14, fontweight="bold")
    for spine in ax.spines.values():
        spine.set_visible(False)
    plt.tight_layout()
    return fig


def plan_to_table_data(plan_steps):
    if not plan_steps:
        return []
    rows = []
    for i, action in enumerate(plan_steps, start=1):
        kind, _ = parse_action(action)
        rows.append({"Step": i, "Action": str(action), "Type": kind})
    return rows


def run_single_test(fn):
    try:
        passed, detail = fn()
        return passed, detail
    except Exception as e:
        return False, f"ERROR: {e}"


TEST_LIST = [
    ("01. Simple direct path", test_module.test_01),
    ("02. Detour after one cell blocked", test_module.test_02),
    ("03. No plan when all routes blocked", test_module.test_03),
    ("04. Goal already satisfied", test_module.test_04),
    ("05. Plan contains pick action", test_module.test_05),
    ("06. Plan contains place action", test_module.test_06),
    ("07. First action is a move", test_module.test_07),
    ("08. Last action is place at delivery", test_module.test_08),
    ("09. Replanning gives a different path", test_module.test_09),
    ("10. No shelf -> no plan", test_module.test_10),
    ("11. Connectivity is symmetric", test_module.test_11),
    ("12. Plan length is exactly 7", test_module.test_12),
    ("13. Multiple cells blocked", test_module.test_13),
    ("14. Cannot block E/D (validation)", test_module.test_14),
    ("15. Chained replanning works", test_module.test_15),
]


# ---------------------------------------------------------------------
# SESSION STATE
# ---------------------------------------------------------------------
if "alt_blocked" not in st.session_state:
    st.session_state.alt_blocked = False
if "original_plan" not in st.session_state:
    st.session_state.original_plan = None
if "alternative_plan" not in st.session_state:
    st.session_state.alternative_plan = None

# --- NEW: history-based simulation state ---
if "sim_history" not in st.session_state:
    st.session_state.sim_history = []       # list of chapter dicts
if "sim_blocked_cells" not in st.session_state:
    st.session_state.sim_blocked_cells = set()
if "sim_current_step" not in st.session_state:
    st.session_state.sim_current_step = 0

if "test_results" not in st.session_state:
    st.session_state.test_results = None


# ---------------------------------------------------------------------
# SIMULATION HELPERS (history-based)
# ---------------------------------------------------------------------
def get_current_sim_state():
    """Rebuild current state by replaying all completed chapters +
    current chapter's executed steps."""
    if not st.session_state.sim_history:
        return wp.build_initial_state()

    state = wp.build_initial_state()

    # Replay completed steps from all chapters
    for chapter in st.session_state.sim_history:
        plan = chapter["plan"]
        if plan is None:
            continue
        for i in range(chapter["steps_executed"]):
            if i < len(plan):
                state = plan[i].apply(state)

    # Replay current chapter's executed steps
    current_chapter = st.session_state.sim_history[-1]
    if current_chapter["plan"]:
        for i in range(st.session_state.sim_current_step):
            if i < len(current_chapter["plan"]):
                state = current_chapter["plan"][i].apply(state)

    return state


def get_current_plan():
    """Current chapter's plan."""
    if not st.session_state.sim_history:
        return None
    return st.session_state.sim_history[-1]["plan"]


def add_replan_chapter(blocked_cells):
    """Add a new replanning chapter from the current state."""
    current_state = get_current_sim_state()
    goal = wp.build_goal_state()

    # Combine previously blocked + newly selected
    new_blocks = st.session_state.sim_blocked_cells | set(blocked_cells)

    # Mark current chapter as completed
    if st.session_state.sim_history:
        st.session_state.sim_history[-1]["steps_executed"] = \
            st.session_state.sim_current_step

    try:
        new_plan = wp.replan(
            current_state, goal,
            newly_blocked_cells=list(new_blocks)
        )
    except ValueError as e:
        st.error(str(e))
        return False

    st.session_state.sim_blocked_cells = new_blocks
    st.session_state.sim_history.append({
        "plan": new_plan,
        "start_state": current_state,
        "blocked_cells": new_blocks.copy(),
        "steps_executed": 0,
        "trigger": f"Replan after blocking {sorted(blocked_cells)}",
    })
    st.session_state.sim_current_step = 0
    return True


def reset_simulation():
    st.session_state.sim_history = []
    st.session_state.sim_blocked_cells = set()
    st.session_state.sim_current_step = 0


def start_fresh_simulation():
    initial = wp.build_initial_state()
    goal = wp.build_goal_state()
    first_plan = wp.plan(initial, goal)
    st.session_state.sim_history = [{
        "plan": first_plan,
        "start_state": initial,
        "blocked_cells": set(),
        "steps_executed": 0,
        "trigger": "Initial plan (7 steps)",
    }]
    st.session_state.sim_blocked_cells = set()
    st.session_state.sim_current_step = 0


# ---------------------------------------------------------------------
# HEADER
# ---------------------------------------------------------------------
st.title("🤖 KRR-A17: Warehouse Pick-and-Place Planner")
st.caption("STRIPS-style state model + BFS planner + dynamic multi-step replanning — interactive demo")

tab1, tab2, tab3, tab4 = st.tabs([
    "🗺️ Planner",
    "🎬 Mid-Execution Simulation",
    "📚 Knowledge Base",
    "✅ 15 Automated Tests",
])


# =====================================================================
# TAB 1: PLANNER
# =====================================================================
with tab1:
    st.subheader("Original Plan vs Alternative Plan (multi-cell blocking)")

    # --- multi-select blocked cells for alternative plan ---
    st.markdown("### 🚧 Choose Cells to Block")
    valid_cells = [
        (r, c) for r in range(wp.NUM_ROWS) for c in range(wp.NUM_COLS)
        if wp.cell_type(r, c) not in ("E", "D", "X")
    ]
    chosen_blocked = st.multiselect(
        "Select any cells to block for alternative plan:",
        options=valid_cells,
        default=[(1, 2)],
        format_func=lambda rc: f"({rc[0]},{rc[1]}) — {wp.cell_type(rc[0], rc[1])}",
        key="tab1_block_select"
    )

    col_left, col_right = st.columns([3, 2])

    with col_left:
        if st.session_state.alt_blocked:
            blocked = set(chosen_blocked)
            path = st.session_state.alternative_plan
            title = f"Alternative Plan ({len(blocked)} cell(s) blocked)"
        elif st.session_state.original_plan:
            blocked = set()
            path = st.session_state.original_plan
            title = "Original Plan (7 steps)"
        else:
            blocked = set()
            path = None
            title = "Warehouse Grid (initial)"
        fig = draw_grid(
            blocked_cells=blocked, path=path,
            robot_pos=(0, 0), item_pos=(0, 2), title=title
        )
        st.pyplot(fig)
        plt.close(fig)

    with col_right:
        st.markdown("### Controls")
        if st.button("▶️ Run Original Plan (7 steps)", use_container_width=True):
            st.session_state.alt_blocked = False
            initial = wp.build_initial_state()
            goal = wp.build_goal_state()
            st.session_state.original_plan = wp.plan(initial, goal)
            st.session_state.alternative_plan = None
            st.rerun()

        if st.button("🔁 Replan with Selected Blocks", use_container_width=True):
            st.session_state.alt_blocked = True
            initial = wp.build_initial_state()
            goal = wp.build_goal_state()
            st.session_state.original_plan = wp.plan(initial, goal)
            try:
                st.session_state.alternative_plan = wp.replan(
                    initial, goal, newly_blocked_cells=list(chosen_blocked)
                )
            except ValueError as e:
                st.error(str(e))
                st.session_state.alternative_plan = None
            st.rerun()

        if st.button("🔄 Reset", use_container_width=True):
            st.session_state.alt_blocked = False
            st.session_state.original_plan = None
            st.session_state.alternative_plan = None
            st.rerun()

        st.markdown("---")
        if st.session_state.original_plan:
            st.success(f"Original plan: {len(st.session_state.original_plan)} steps")
        if st.session_state.alt_blocked:
            if st.session_state.alternative_plan is None:
                st.error("No plan found — all routes blocked.")
            elif len(st.session_state.alternative_plan) == 0:
                st.info("Goal already satisfied — empty plan.")
            else:
                st.info(f"Alternative plan: {len(st.session_state.alternative_plan)} steps")

        # --- Quick scenario presets ---
        st.markdown("### ⚡ Quick Scenarios")
        presets = {
            "Detour (1,2)": [(1, 2)],
            "Double Block": [(1, 2), (2, 2)],
            "Start Trapped": [(0, 1), (1, 0)],
            "All Routes Blocked": [(1, 3), (2, 2), (3, 3)],
        }
        for name, cells in presets.items():
            if st.button(name, use_container_width=True, key=f"preset_{name}"):
                initial = wp.build_initial_state()
                goal = wp.build_goal_state()
                st.session_state.original_plan = wp.plan(initial, goal)
                st.session_state.alt_blocked = True
                try:
                    st.session_state.alternative_plan = wp.replan(
                        initial, goal, newly_blocked_cells=cells
                    )
                except ValueError as e:
                    st.error(str(e))
                st.rerun()

    if st.session_state.original_plan and not st.session_state.alt_blocked:
        st.markdown("### 📋 Original Plan (BFS optimal, 7 steps)")
        st.table(plan_to_table_data(st.session_state.original_plan))

    if st.session_state.alt_blocked and st.session_state.alternative_plan:
        st.markdown("### 📋 Alternative Plan")
        st.table(plan_to_table_data(st.session_state.alternative_plan))


# =====================================================================
# TAB 2: MID-EXECUTION SIMULATION (History-Based, Multi-Replan)
# =====================================================================
with tab2:
    st.subheader("🎬 Mid-Execution Replanning Simulation")
    st.caption(
        "Execute steps → block ANY cells (audience can choose) → replan from "
        "CURRENT position → repeat as many times as you want."
    )

    # --- Start / Reset ---
    col_start, col_reset, col_metric1, col_metric2 = st.columns(4)
    with col_start:
        if st.button("🎬 Start Fresh Simulation", use_container_width=True):
            start_fresh_simulation()
            st.rerun()
    with col_reset:
        if st.button("🔄 Reset Simulation", use_container_width=True):
            reset_simulation()
            st.rerun()
    with col_metric1:
        if st.session_state.sim_history:
            st.metric("Chapters (Replans)", len(st.session_state.sim_history))
    with col_metric2:
        if st.session_state.sim_history:
            st.metric("Blocked Cells", len(st.session_state.sim_blocked_cells))

    # --- If simulation is running ---
    if st.session_state.sim_history:
        current_chapter = st.session_state.sim_history[-1]
        plan = current_chapter["plan"]
        total = len(plan) if plan else 0

        # --- If current chapter has NO plan ---
        if plan is None:
            st.error("❌ NO PLAN — all routes blocked. Reset or try fewer blocks.")
            # Still show history
            if len(st.session_state.sim_history) > 1:
                st.markdown("### 📜 Replanning History")
                for i, ch in enumerate(st.session_state.sim_history):
                    status = "✅" if ch["plan"] is not None else "❌"
                    st.markdown(
                        f"**Chapter {i+1}** {status} — {ch['trigger']} "
                        f"(plan length: {len(ch['plan']) if ch['plan'] else 'None'})"
                    )
        else:
            # --- Step slider ---
            step = st.slider(
                "Execution step (current chapter)",
                0, total,
                value=min(st.session_state.sim_current_step, total),
                key=f"sim_slider_{len(st.session_state.sim_history)}"
            )
            st.session_state.sim_current_step = step

            # --- Rebuild current state ---
            state = get_current_sim_state()
            robot_pos = extract_robot_pos(state)
            item_pos = extract_item_pos(state)
            blocked = st.session_state.sim_blocked_cells

            # --- Grid + Facts ---
            col1, col2 = st.columns([3, 2])
            with col1:
                fig = draw_grid(
                    blocked_cells=blocked,
                    path=None,
                    robot_pos=robot_pos,
                    item_pos=item_pos,
                    title=f"Robot at step {step}/{total} — Chapter {len(st.session_state.sim_history)}"
                )
                st.pyplot(fig)
                plt.close(fig)

            with col2:
                st.markdown("### Current Facts")
                for f in sorted(state):
                    if "connected" not in f:
                        st.code(f, language=None)
                st.markdown("---")
                st.markdown(f"**Blocked cells:** {sorted(st.session_state.sim_blocked_cells) or 'None'}")

            # --- Audience-driven cell blocking ---
            st.markdown("---")
            st.markdown("### 🚧 Block Cells Now (Audience Choice)")

            available_cells = [
                (r, c)
                for r in range(wp.NUM_ROWS)
                for c in range(wp.NUM_COLS)
                if wp.cell_type(r, c) not in ("E", "D", "X")
                and (r, c) not in st.session_state.sim_blocked_cells
            ]

            selected_to_block = st.multiselect(
                "Select cells to block (can be multiple):",
                options=available_cells,
                format_func=lambda rc: f"({rc[0]},{rc[1]}) — {wp.cell_type(rc[0], rc[1])}",
                key=f"sim_block_select_{len(st.session_state.sim_history)}"
            )

            col_block, col_warn = st.columns([2, 2])
            with col_block:
                if st.button("🚧 Block Selected & Replan", use_container_width=True):
                    if selected_to_block:
                        ok = add_replan_chapter(selected_to_block)
                        if ok:
                            st.rerun()
                    else:
                        st.warning("Select at least one cell to block.")
            with col_warn:
                if not available_cells:
                    st.warning("No more cells available to block.")

            # --- Chapter history ---
            if len(st.session_state.sim_history) > 1:
                st.markdown("### 📜 Replanning History")
                for i, ch in enumerate(st.session_state.sim_history):
                    status = "✅" if ch["plan"] is not None else "❌"
                    plan_len = len(ch["plan"]) if ch["plan"] else "None"
                    st.markdown(
                        f"**Chapter {i+1}** {status} — {ch['trigger']} "
                        f"(plan length: {plan_len})"
                    )

            # --- Remaining plan table ---
            st.markdown("### Remaining Plan (Current Chapter)")
            remaining = plan[step:]
            if remaining:
                st.table(plan_to_table_data(remaining))
            else:
                st.info("Plan fully executed.")

            # --- Goal check ---
            if step == total and total > 0:
                if "place" in str(plan[-1]):
                    st.balloons()
                    st.success("🎉 Goal reached! Item delivered.")
    else:
        st.info("Click '🎬 Start Fresh Simulation' to begin.")


# =====================================================================
# TAB 3: KNOWLEDGE BASE
# =====================================================================
with tab3:
    st.subheader("Knowledge Representation")
    col_a, col_b = st.columns(2)

    with col_a:
        st.markdown("#### Initial State Facts")
        initial = wp.build_initial_state()
        robot_facts = [f for f in initial if not f.startswith("connected(")]
        conn_facts = [f for f in initial if f.startswith("connected(")]
        st.markdown(
            f"**{len(initial)} total facts** "
            f"({len(conn_facts)} connectivity + {len(robot_facts)} core)"
        )
        for f in sorted(robot_facts):
            st.code(f, language=None)
        with st.expander(f"Show all {len(conn_facts)} connectivity facts"):
            for f in sorted(conn_facts):
                st.code(f, language=None)

    with col_b:
        st.markdown("#### Goal State")
        for f in sorted(wp.build_goal_state()):
            st.code(f, language=None)

        st.markdown("#### STRIPS Action Schemas")
        schemas = pd.DataFrame([
            {"Action": "move(A,B)",
             "Preconditions": "robot_at(A), connected(A,B)",
             "Add": "robot_at(B)",
             "Delete": "robot_at(A)"},
            {"Action": "pick(item1,L)",
             "Preconditions": "robot_at(L), item_at(item1,L), hand_empty()",
             "Add": "holding(item1)",
             "Delete": "item_at(item1,L), hand_empty()"},
            {"Action": "place(item1,L)",
             "Preconditions": "robot_at(L), delivery_station(L), holding(item1)",
             "Add": "item_at(item1,L), hand_empty()",
             "Delete": "holding(item1)"},
        ])
        st.table(schemas)

        st.markdown("#### Protected Cells (cannot be blocked)")
        st.code(f"E: (0,0)   D: (2,3)", language=None)


# =====================================================================
# TAB 4: TESTS
# =====================================================================
with tab4:
    st.subheader("15 Automated Test Cases")

    if st.button("▶️ Run All 15 Tests", use_container_width=False):
        results = []
        for name, fn in TEST_LIST:
            passed, detail = run_single_test(fn)
            results.append({
                "Test": name,
                "Result": "PASS" if passed else "FAIL",
                "Detail": detail,
            })
        st.session_state.test_results = results

    if st.session_state.test_results:
        results = st.session_state.test_results
        passed_count = sum(1 for r in results if r["Result"] == "PASS")

        col1, col2, col3 = st.columns(3)
        col1.metric("Total", len(results))
        col2.metric("Passed", passed_count)
        col3.metric("Failed", len(results) - passed_count)

        df = pd.DataFrame(results)
        st.dataframe(df, use_container_width=True, hide_index=True)