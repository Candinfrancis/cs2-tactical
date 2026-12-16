import '@testing-library/jest-dom/vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { HeatmapPanel } from '../HeatmapPanel';

describe('HeatmapPanel', () => {
  it('renders cross-filters, triggers kill duel focus, and displays FOV verdict badge', () => {
    const onOpenDuelFocus = vi.fn();
    const onChangeBudget = vi.fn();
    const onChangeTime = vi.fn();

    const { rerender } = render(
      <HeatmapPanel
        mapSlug="mirage"
        playerName="Tester"
        onlySelectedPlayer={true}
        onToggleOnlySelectedPlayer={vi.fn()}
        showKills={true}
        onToggleKills={vi.fn()}
        showDeaths={true}
        onToggleDeaths={vi.fn()}
        showUtility={false}
        onToggleUtility={vi.fn()}
        showCallouts={false}
        onToggleCallouts={vi.fn()}
        budgetFilter="ALL"
        onChangeBudgetFilter={onChangeBudget}
        timeFilter="ALL"
        onChangeTimeFilter={onChangeTime}
        mapCallouts={[]}
        visiblePoints={[
          {
            id: 42,
            match_id: 1,
            round_num: 3,
            tick: 1200,
            event_type: 'DEATH',
            player_name: 'Tester',
            side: 'CT',
            weapon: 'AK-47',
            callout: 'Mid',
            radar_x: 50,
            radar_y: 50,
            is_headshot: 0,
          },
        ]}
        duelFocus={null}
        duelLoading={false}
        onOpenDuelFocus={onOpenDuelFocus}
        onClearDuelFocus={vi.fn()}
      />
    );

    fireEvent.click(screen.getByRole('button', { name: 'Full' }));
    expect(onChangeBudget).toHaveBeenCalledWith('FULL_BUY');

    fireEvent.click(screen.getByRole('button', { name: '0–20s' }));
    expect(onChangeTime).toHaveBeenCalledWith('EARLY_20S');

    const pointEl = screen.getByTitle(/R3 DEATH/);
    fireEvent.click(pointEl);
    expect(onOpenDuelFocus).toHaveBeenCalledWith(42);

    rerender(
      <HeatmapPanel
        mapSlug="mirage"
        playerName="Tester"
        onlySelectedPlayer={true}
        onToggleOnlySelectedPlayer={vi.fn()}
        showKills={true}
        onToggleKills={vi.fn()}
        showDeaths={true}
        onToggleDeaths={vi.fn()}
        showUtility={false}
        onToggleUtility={vi.fn()}
        showCallouts={false}
        onToggleCallouts={vi.fn()}
        budgetFilter="ALL"
        onChangeBudgetFilter={onChangeBudget}
        timeFilter="ALL"
        onChangeTimeFilter={onChangeTime}
        mapCallouts={[]}
        visiblePoints={[]}
        duelFocus={{
          round_num: 3,
          event: {
            id: 42,
            match_id: 1,
            round_num: 3,
            tick: 1200,
            event_type: 'DEATH',
            player_name: 'Tester',
            side: 'CT',
            weapon: 'AK-47',
            callout: 'Mid',
            radar_x: 50,
            radar_y: 50,
            is_headshot: 0,
          },
          you_point: { player_name: 'Tester', side: 'CT', x: 50, y: 50, callout: 'Mid', yaw: 0 },
          opponent_point: { player_name: 'Enemy', side: 'TR', x: 30, y: 50, callout: 'Top Mid', yaw: 0 },
          duel_angle_classification: 'BACKSTAB',
          duel_angle_label_pt: 'De costas / Timing',
          verdict_pt: 'Ronda 3: Morto por Enemy.',
        }}
        duelLoading={false}
        onOpenDuelFocus={onOpenDuelFocus}
        onClearDuelFocus={vi.fn()}
      />
    );

    expect(screen.getByText('De costas / Timing')).toBeInTheDocument();
  });
});
