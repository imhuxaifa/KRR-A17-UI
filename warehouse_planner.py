"""KRR-A17: Warehouse Pick-and-Place Planning Agent
STRIPS-style state/action model + BFS planner + replanning.

This program simulates a warehouse robot that:
  1. Starts at an entrance ('E')
  2. Picks an item from a shelf ('S')
  3. Delivers it to a delivery station ('D')
  4. Re-plans if a path is blocked ('X')
"""
from collections import deque
import copy


# =====================================================================
# SECTION 1: WORLD MODEL (the warehouse grid)
# =====================================================================
# Legend:
#   E = Entrance (robot starts here)
#   S = Shelf (item is stored here)
#   D = Delivery station (item must end up here)
#   X = Blocked cell (robot cannot pass)
#   . = Free space
GRID = [
    ["E", ".", "S", "."],
    [".", "X", ".", "."],
    [".", ".", ".", "D"],
    ["S", ".", "X", "."],
]
NUM_ROWS = len(GRID)
NUM_COLS = len(GRID[0])


def cell_type(row, column):
    """Return what kind of cell this is (E/S/D/X/.)."""
    return GRID[row][column]


def is_blocked(row, column):
    """True if this cell is an obstacle (X)."""
    return GRID[row][column] == "X"


def get_neighbours(row, column):
    """Return all adjacent cells (up/down/left/right) that are not blocked."""
    adjacent_cells = []
    for delta_row, delta_col in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
        neighbour_row = row + delta_row
        neighbour_col = column + delta_col
        inside_grid = (0 <= neighbour_row < NUM_ROWS and
                       0 <= neighbour_col < NUM_COLS)
        if inside_grid and not is_blocked(neighbour_row, neighbour_col):
            adjacent_cells.append((neighbour_row, neighbour_col))
    return adjacent_cells


def make_location_name(row, column):
    """Turn coordinates into a string like 'loc_2_3' for readability."""
    return f"loc_{row}_{column}"


def parse_location_name(location_string):
    """Reverse of make_location_name: 'loc_2_3' -> (2, 3)."""
    without_prefix = location_string.replace("loc_", "")
    row_str, col_str = without_prefix.split("_")
    return int(row_str), int(col_str)


def get_protected_cells():
    """Return set of cells that must never be blocked (E and D)."""
    protected = set()
    for r in range(NUM_ROWS):
        for c in range(NUM_COLS):
            if GRID[r][c] in ("E", "D"):
                protected.add((r, c))
    return protected


# =====================================================================
# SECTION 2: STATE REPRESENTATION
# =====================================================================

def build_initial_state():
    """Build the starting state of the world from the GRID."""
    facts = set()

    # Fact 1: where is the robot? (at 'E')
    for row in range(NUM_ROWS):
        for column in range(NUM_COLS):
            if cell_type(row, column) == "E":
                facts.add(f"robot_at({make_location_name(row, column)})")

    # Fact 2: which cells are connected? (for each passable cell)
    for row in range(NUM_ROWS):
        for column in range(NUM_COLS):
            if is_blocked(row, column):
                continue
            current_loc = make_location_name(row, column)
            for neighbour_row, neighbour_col in get_neighbours(row, column):
                neighbour_loc = make_location_name(neighbour_row, neighbour_col)
                facts.add(f"connected({current_loc},{neighbour_loc})")

    # Fact 3: where is the item? (on the first 'S' shelf we find)
    item_placed = False
    for row in range(NUM_ROWS):
        for column in range(NUM_COLS):
            if cell_type(row, column) == "S":
                facts.add(f"item_at(item1,{make_location_name(row, column)})")
                item_placed = True
                break
        if item_placed:
            break

    # Fact 4: the robot's hand is empty at the start
    facts.add("hand_empty()")

    # Fact 5: where is the delivery station? (at 'D')
    for row in range(NUM_ROWS):
        for column in range(NUM_COLS):
            if cell_type(row, column) == "D":
                facts.add(f"delivery_station({make_location_name(row, column)})")

    return frozenset(facts)


def build_goal_state():
    """The goal: item1 must be at the delivery station 'D'."""
    for row in range(NUM_ROWS):
        for column in range(NUM_COLS):
            if cell_type(row, column) == "D":
                goal_fact = f"item_at(item1,{make_location_name(row, column)})"
                return frozenset({goal_fact})
    raise RuntimeError("No delivery station 'D' found in the grid!")


# =====================================================================
# SECTION 3: ACTIONS (STRIPS-style)
# =====================================================================

class Action:
    def __init__(self, action_name, preconditions, add_effects, del_effects):
        self.action_name = action_name
        self.preconditions = frozenset(preconditions)
        self.add_effects = frozenset(add_effects)
        self.del_effects = frozenset(del_effects)

    def is_applicable(self, state):
        """Can this action run in the given state?"""
        return self.preconditions.issubset(state)

    def apply(self, state):
        """Return the new state after running this action."""
        new_state = (state - self.del_effects) | self.add_effects
        return new_state

    def __repr__(self):
        return self.action_name


def generate_all_actions(state):
    """Produce every action that is currently applicable."""
    possible_actions = []

    # ----- MOVE actions -----
    for fact in state:
        if fact.startswith("robot_at("):
            current_location = fact[len("robot_at("):-1]
            row, column = parse_location_name(current_location)
            for neighbour_row, neighbour_col in get_neighbours(row, column):
                next_location = make_location_name(neighbour_row, neighbour_col)
                possible_actions.append(Action(
                    action_name=f"move({current_location},{next_location})",
                    preconditions={
                        f"robot_at({current_location})",
                        f"connected({current_location},{next_location})"
                    },
                    add_effects={f"robot_at({next_location})"},
                    del_effects={f"robot_at({current_location})"}
                ))

    # ----- PICK action -----
    for fact in state:
        if fact.startswith("robot_at("):
            current_location = fact[len("robot_at("):-1]
            item_here = f"item_at(item1,{current_location})"
            if item_here in state and "hand_empty()" in state:
                possible_actions.append(Action(
                    action_name=f"pick(item1,{current_location})",
                    preconditions={
                        f"robot_at({current_location})",
                        item_here,
                        "hand_empty()"
                    },
                    add_effects={"holding(item1)"},
                    del_effects={item_here, "hand_empty()"}
                ))

    # ----- PLACE action -----
    for fact in state:
        if fact.startswith("robot_at(") and "holding(item1)" in state:
            current_location = fact[len("robot_at("):-1]
            if f"delivery_station({current_location})" in state:
                possible_actions.append(Action(
                    action_name=f"place(item1,{current_location})",
                    preconditions={
                        f"robot_at({current_location})",
                        f"delivery_station({current_location})",
                        "holding(item1)"
                    },
                    add_effects={
                        f"item_at(item1,{current_location})",
                        "hand_empty()"
                    },
                    del_effects={"holding(item1)"}
                ))

    return possible_actions


# =====================================================================
# SECTION 4: BFS PLANNER
# =====================================================================

def plan(initial_state, goal_state):
    """Breadth-First Search: find the shortest sequence of actions."""
    if goal_state.issubset(initial_state):
        return []

    frontier = deque()
    frontier.append((initial_state, []))
    visited_states = {initial_state}

    while frontier:
        current_state, current_path = frontier.popleft()

        for action in generate_all_actions(current_state):
            next_state = action.apply(current_state)

            if next_state in visited_states:
                continue

            next_path = current_path + [action]

            if goal_state.issubset(next_state):
                return next_path

            visited_states.add(next_state)
            frontier.append((next_state, next_path))

    return None


# =====================================================================
# SECTION 5: REPLANNING (updated with validation)
# =====================================================================

def replan(current_state, goal_state, newly_blocked_cells):
    """Re-run the planner after some cells became blocked.

    Args:
        current_state: frozenset of facts representing the robot's current state
        goal_state: frozenset of goal facts
        newly_blocked_cells: list/set of (row, col) tuples to block

    Returns:
        list of Actions (plan), [] if goal already satisfied, or None if unreachable

    Raises:
        ValueError: if trying to block protected cells (E or D)
    """
    global GRID

    newly_blocked_cells = list(newly_blocked_cells)

    # --- Validation: E and D cells cannot be blocked ---
    protected = get_protected_cells()
    invalid = set(newly_blocked_cells) & protected
    if invalid:
        raise ValueError(
            f"Cannot block protected cells (E/D): {sorted(invalid)}"
        )

    # --- Copy grid and mark blocked cells ---
    updated_grid = copy.deepcopy(GRID)
    for blocked_row, blocked_col in newly_blocked_cells:
        # Bounds check
        if not (0 <= blocked_row < NUM_ROWS and 0 <= blocked_col < NUM_COLS):
            raise ValueError(f"Cell out of bounds: ({blocked_row},{blocked_col})")
        updated_grid[blocked_row][blocked_col] = "X"

    old_grid = GRID
    GRID = updated_grid

    try:
        # Prune connectivity facts under CWA
        cleaned_state = set()
        for fact in current_state:
            if fact.startswith("connected("):
                inner = fact[len("connected("):-1]
                loc_a_str, loc_b_str = inner.split(",")
                row_a, col_a = parse_location_name(loc_a_str)
                row_b, col_b = parse_location_name(loc_b_str)

                if (updated_grid[row_a][col_a] == "X" or
                        updated_grid[row_b][col_b] == "X"):
                    continue
                cleaned_state.add(fact)
            else:
                cleaned_state.add(fact)

        return plan(frozenset(cleaned_state), goal_state)
    finally:
        GRID = old_grid


# =====================================================================
# SECTION 6: PRETTY-PRINT HELPERS
# =====================================================================

def print_section_header(title):
    """Print a nice, easy-to-spot header."""
    bar = "=" * 60
    print(f"\n{bar}")
    print(f"  {title}")
    print(bar)


def show_plan(plan_steps):
    """Print a plan, or a clear message if no plan was found."""
    if plan_steps is None:
        print("  >> No plan could be found (goal is unreachable).")
        return

    if len(plan_steps) == 0:
        print("  >> Goal is already satisfied. No actions needed.")
        return

    print(f"  Plan found: {len(plan_steps)} action(s)")
    print()
    for step_number, action in enumerate(plan_steps, start=1):
        print(f"    Step {step_number}: {action}")


# =====================================================================
# SECTION 7: MAIN DEMO
# =====================================================================

if __name__ == "__main__":
    print_section_header("WAREHOUSE GRID")
    for row_index, row_cells in enumerate(GRID):
        print(f"  Row {row_index}: " + "  ".join(row_cells))

    initial_state = build_initial_state()
    goal_state = build_goal_state()

    print_section_header("INITIAL STATE (facts that are true right now)")
    for fact in sorted(initial_state):
        print(f"  - {fact}")

    print_section_header("GOAL STATE (what we want to achieve)")
    for fact in sorted(goal_state):
        print(f"  - {fact}")

    print_section_header("PLANNING (searching for the shortest plan)")
    first_plan = plan(initial_state, goal_state)
    show_plan(first_plan)

    # -----------------------------------------------------------------
    # REPLANNING SCENARIOS (single + multiple cells)
    # -----------------------------------------------------------------
    print_section_header("REPLANNING SCENARIO 1: cell (1,2) blocked")
    alt1 = replan(initial_state, goal_state, newly_blocked_cells=[(1, 2)])
    show_plan(alt1)

    print_section_header("REPLANNING SCENARIO 2: cells (1,2) and (2,2) blocked")
    alt2 = replan(initial_state, goal_state,
                  newly_blocked_cells=[(1, 2), (2, 2)])
    show_plan(alt2)

    print_section_header("REPLANNING SCENARIO 3: cells (0,1) and (1,0) blocked")
    alt3 = replan(initial_state, goal_state,
                  newly_blocked_cells=[(0, 1), (1, 0)])
    show_plan(alt3)

    print_section_header("REPLANNING SCENARIO 4: ALL routes blocked")
    alt4 = replan(initial_state, goal_state,
                  newly_blocked_cells=[(1, 3), (2, 2), (3, 3)])
    show_plan(alt4)

    # -----------------------------------------------------------------
    # MID-EXECUTION REPLANNING (single + chained)
    # -----------------------------------------------------------------
    print_section_header("MID-EXECUTION REPLANNING (Simulation)")
    current_state = build_initial_state()
    plan_steps = plan(current_state, goal_state)

    if plan_steps and len(plan_steps) > 2:
        print("  Executing first 2 steps of the plan...")
        current_state = plan_steps[0].apply(current_state)
        current_state = plan_steps[1].apply(current_state)

        robot_pos = [f for f in current_state if 'robot_at' in f][0]
        print(f"  Robot is now at: {robot_pos}")

        print("  >> ALERT: Path ahead is suddenly blocked at (1,2)!")
        new_plan = replan(current_state, goal_state,
                          newly_blocked_cells=[(1, 2)])
        print("  >> Replanning from CURRENT location...")
        show_plan(new_plan)

        # Chained replan: block another cell after 1 more step
        if new_plan and len(new_plan) > 1:
            print("\n  Executing 1 more step of the new plan...")
            current_state = new_plan[0].apply(current_state)
            robot_pos = [f for f in current_state if 'robot_at' in f][0]
            print(f"  Robot is now at: {robot_pos}")

            print("  >> ALERT: Another blockage at (2,2)!")
            chained_plan = replan(current_state, goal_state,
                                  newly_blocked_cells=[(1, 2), (2, 2)])
            print("  >> Chained replanning from CURRENT location...")
            show_plan(chained_plan)

    print_section_header("SUMMARY")
    print(f"  Original plan     : {len(first_plan) if first_plan else 'None'} steps")
    print(f"  Alt (1,2)         : {len(alt1) if alt1 else 'No plan'} steps")
    print(f"  Alt (1,2)+(2,2)   : {len(alt2) if alt2 else 'No plan'} steps")
    print(f"  Alt (0,1)+(1,0)   : {len(alt3) if alt3 else 'No plan'} steps")
    print(f"  Alt all blocked   : {len(alt4) if alt4 else 'No plan'} steps")
    print("=" * 60)