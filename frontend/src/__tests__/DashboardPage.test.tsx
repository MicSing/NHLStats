import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { rest } from 'msw'
import { server } from '../mocks/server'
import { AuthProvider } from '../context/AuthContext'
import { ThemeProvider } from '../context/ThemeContext'
import DashboardPage from '../pages/DashboardPage'
import PlusMinusChart from '../components/charts/PlusMinusChart'
import TopScorersChart from '../components/charts/TopScorersChart'
import PenaltyLeadersChart from '../components/charts/PenaltyLeadersChart'
import EarningsChart from '../components/charts/EarningsChart'
import type { UserSeasonStats, RosterScorerByUser, RosterPenalizedByUser } from '../types/stats'
import type { SeasonalUserEarnings } from '../types/stats'
import type { User } from '../types/user'
import type { Season } from '../types/season'

function renderDashboard() {
    return render(
        <ThemeProvider>
            <AuthProvider>
                <MemoryRouter initialEntries={['/dashboard']}>
                    <Routes>
                        <Route path="/dashboard" element={<DashboardPage />} />
                    </Routes>
                </MemoryRouter>
            </AuthProvider>
        </ThemeProvider>,
    )
}

const mockStats: UserSeasonStats[] = [
    { userId: 1, userName: 'Player One', totalPlus: 5, totalMinus: 3, earnings: 0.75, bettingBalance: 0 },
    { userId: 2, userName: 'Player Two', totalPlus: 2, totalMinus: 7, earnings: -2.5, bettingBalance: 0 },
]

const mockRosterScorers: RosterScorerByUser[] = [
    {
        rosterPlayerId: 1,
        firstName: 'Player',
        surname: 'One',
        teamShortName: null,
        totalCount: 10,
        userCounts: [{ userId: 1, userName: 'Player One', count: 10 }],
    },
    {
        rosterPlayerId: 2,
        firstName: 'Player',
        surname: 'Two',
        teamShortName: null,
        totalCount: 7,
        userCounts: [{ userId: 2, userName: 'Player Two', count: 7 }],
    },
]

const mockRosterPenalized: RosterPenalizedByUser[] = [
    {
        rosterPlayerId: 1,
        firstName: 'Player',
        surname: 'One',
        teamShortName: null,
        totalCount: 10,
        userCounts: [{ userId: 1, userName: 'Player One', count: 10 }],
    },
    {
        rosterPlayerId: 2,
        firstName: 'Player',
        surname: 'Two',
        teamShortName: null,
        totalCount: 7,
        userCounts: [{ userId: 2, userName: 'Player Two', count: 7 }],
    },
]

const mockEarningsBySeason: SeasonalUserEarnings[] = [
    {
        seasonId: 1,
        userEarnings: [
            { userId: 1, earnings: 0.50 },
            { userId: 2, earnings: 1.25 },
        ],
    },
    {
        seasonId: 2,
        userEarnings: [
            { userId: 1, earnings: 0.25 },
        ],
    },
]

const mockUsers: User[] = [
    { id: 1, name: 'Player One', isActive: true },
    { id: 2, name: 'Player Two', isActive: true },
]

const mockSeasons: Season[] = [
    {
        id: 1,
        name: '2023-24',
        hostedTeamId: null,
        hostedTeamName: null,
        startedOn: '2023-09-01',
        status: 'Active',
        parentSeasonId: null,
        leagueType: 'NHL',
        nhlYear: null,
        console: null,
        pointsEnabled: true,
    },
    {
        id: 2,
        name: '2024-25',
        hostedTeamId: null,
        hostedTeamName: null,
        startedOn: '2024-09-01',
        status: 'Active',
        parentSeasonId: null,
        leagueType: 'NHL',
        nhlYear: null,
        console: null,
        pointsEnabled: true,
    },
]

// ── PlusMinusChart ──────────────────────────────────────────────────────────

describe('PlusMinusChart', () => {
    test('renders with correct data points', () => {
        render(<ThemeProvider><PlusMinusChart data={mockStats} /></ThemeProvider>)
        expect(screen.getByRole('img', { name: /plus minus chart/i })).toBeInTheDocument()
        expect(screen.getAllByText('Player One').length).toBeGreaterThan(0)
        expect(screen.getAllByText('Player Two').length).toBeGreaterThan(0)
    })

    test('handles empty data gracefully', () => {
        render(<ThemeProvider><PlusMinusChart data={[]} /></ThemeProvider>)
        expect(screen.getByText(/no data available/i)).toBeInTheDocument()
    })
})

// ── TopScorersChart ─────────────────────────────────────────────────────────

describe('TopScorersChart', () => {
    test('renders bars for each roster player', () => {
        render(<ThemeProvider><TopScorersChart data={mockRosterScorers} /></ThemeProvider>)
        expect(screen.getByRole('img', { name: /top scorers chart/i })).toBeInTheDocument()
        expect(screen.getAllByText('Player One').length).toBeGreaterThan(0)
        expect(screen.getAllByText('Player Two').length).toBeGreaterThan(0)
    })

    test('handles empty data gracefully', () => {
        render(<ThemeProvider><TopScorersChart data={[]} /></ThemeProvider>)
        expect(screen.getByText(/no data available/i)).toBeInTheDocument()
    })
})

// ── PenaltyLeadersChart ─────────────────────────────────────────────────────

describe('PenaltyLeadersChart', () => {
    test('renders bars for each roster player', () => {
        render(<ThemeProvider><PenaltyLeadersChart data={mockRosterPenalized} /></ThemeProvider>)
        expect(screen.getByRole('img', { name: /penalty leaders chart/i })).toBeInTheDocument()
        expect(screen.getAllByText('Player One').length).toBeGreaterThan(0)
        expect(screen.getAllByText('Player Two').length).toBeGreaterThan(0)
    })

    test('handles empty data gracefully', () => {
        render(<ThemeProvider><PenaltyLeadersChart data={[]} /></ThemeProvider>)
        expect(screen.getByText(/no data available/i)).toBeInTheDocument()
    })
})

// ── EarningsChart ───────────────────────────────────────────────────────────

describe('EarningsChart', () => {
    test('renders stacked bars with user names', () => {
        render(
            <ThemeProvider>
                <EarningsChart
                    data={mockEarningsBySeason}
                    selectedSeasonId={null}
                    users={mockUsers}
                    seasons={mockSeasons}
                />
            </ThemeProvider>
        )
        expect(screen.getByRole('img', { name: /earnings chart/i })).toBeInTheDocument()
        expect(screen.getAllByText('Player One').length).toBeGreaterThan(0)
        expect(screen.getAllByText('Player Two').length).toBeGreaterThan(0)
    })

    test('handles empty data gracefully', () => {
        render(
            <ThemeProvider>
                <EarningsChart
                    data={[]}
                    selectedSeasonId={null}
                    users={mockUsers}
                    seasons={mockSeasons}
                />
            </ThemeProvider>
        )
        expect(screen.getByText(/no data available/i)).toBeInTheDocument()
    })
})

// ── DashboardPage ───────────────────────────────────────────────────────────

describe('DashboardPage', () => {
    beforeEach(() => {
        localStorage.clear()
    })

    test('renders page heading', async () => {
        renderDashboard()
        expect(await screen.findByRole('heading', { name: /dashboard/i })).toBeInTheDocument()
    })

    test('loads and shows all seasons in selector', async () => {
        renderDashboard()
        expect(await screen.findByText('2023-24')).toBeInTheDocument()
        expect(screen.getByText('2024-25')).toBeInTheDocument()
    })

    test('shows earnings chart on load', async () => {
        renderDashboard()
        // Earnings section is always present
        expect(await screen.findByTestId('earnings-section')).toBeInTheDocument()
        // When a season is auto-selected, the section shows "Season Earnings"
        const section = screen.getByTestId('earnings-section')
        expect(section).toHaveTextContent(/season earnings/i)
    })

    test('season filter updates plus/minus chart data', async () => {
        const user = userEvent.setup()
        renderDashboard()
        const select = await screen.findByRole('combobox', { name: /select season/i })
        await user.selectOptions(select, '1')
        // After selecting season 1, Player One should appear in plus/minus chart
        await waitFor(() => {
            expect(screen.getByRole('img', { name: /plus minus chart/i })).toBeInTheDocument()
        })
        expect(screen.getAllByText('Player One').length).toBeGreaterThan(0)
    })

    test('season filter updates top scorers chart data', async () => {
        const user = userEvent.setup()
        renderDashboard()
        const select = await screen.findByRole('combobox', { name: /select season/i })
        await user.selectOptions(select, '1')
        await waitFor(() => {
            expect(screen.getByRole('img', { name: /top scorers chart/i })).toBeInTheDocument()
        })
    })

    test('season filter updates penalty leaders chart data', async () => {
        const user = userEvent.setup()
        renderDashboard()
        const select = await screen.findByRole('combobox', { name: /select season/i })
        await user.selectOptions(select, '1')
        await waitFor(() => {
            expect(screen.getByRole('img', { name: /penalty leaders chart/i })).toBeInTheDocument()
        })
    })

    test('switching to all seasons shows all-time earnings heading', async () => {
        const user = userEvent.setup()
        renderDashboard()

        const select = await screen.findByRole('combobox', { name: /select season/i })
        await user.selectOptions(select, '')

        const section = await screen.findByTestId('earnings-section')
        expect(section).toHaveTextContent(/all-time earnings/i)
    })

    describe('seasons without plus/minus points', () => {
        const BASE = 'http://localhost:5000'
        const seasonsWithNoPoints = [
            { id: 1, name: '2023-24', hostedTeamId: 1, hostedTeamName: 'Boston Bruins', startedOn: '2023-10-01T00:00:00', status: 'Complete', parentSeasonId: null, leagueType: 'NHL', pointsEnabled: true },
            { id: 2, name: '2024-25', hostedTeamId: 2, hostedTeamName: 'Edmonton Oilers', startedOn: '2024-10-01T00:00:00', status: 'Complete', parentSeasonId: null, leagueType: 'NHL', pointsEnabled: true },
            { id: 3, name: 'Goals Only', hostedTeamId: 2, hostedTeamName: 'Edmonton Oilers', startedOn: '2025-10-01T00:00:00', status: 'Active', parentSeasonId: null, leagueType: 'NHL', pointsEnabled: false },
        ]
        const emptyDashboard = {
            seasonStats: [], earningsBySeason: [], trendData: [], rosterScorers: [], rosterPenalized: [],
            allTimeStats: [], allTimeEarnings: { userEarnings: [], totalCollected: 0, canBeCollected: 0, totalExpenses: 0 },
            allTimePlusMinusTrend: [], allTimeRosterScorers: [], allTimeRosterPenalized: [],
            bettingBalanceTrend: [], allTimeBettingBalanceTrend: [], betDeltaTrend: [], allTimeBetDeltaTrend: [],
            plusMinusTrendBySeason: [], bettingTrendsBySeason: [],
        }
        let dashboardQueries: (string | null)[]

        beforeEach(() => {
            sessionStorage.clear()
            dashboardQueries = []
            server.use(
                rest.get(`${BASE}/api/seasons`, (_req, res, ctx) => res(ctx.json(seasonsWithNoPoints))),
                rest.get(`${BASE}/api/stats/dashboard`, (req, res, ctx) => {
                    dashboardQueries.push(req.url.searchParams.get('includeNoPointsSeasons'))
                    return res(ctx.json(emptyDashboard))
                }),
            )
        })

        afterEach(() => {
            sessionStorage.clear()
        })

        test('are hidden by default and the latest season with points is selected', async () => {
            renderDashboard()

            const toggle = await screen.findByRole('switch', { name: /include seasons without/i })
            expect(toggle).toHaveAttribute('aria-checked', 'false')
            const select = screen.getByRole('combobox', { name: /select season/i }) as HTMLSelectElement
            expect(screen.queryByRole('option', { name: 'Goals Only' })).not.toBeInTheDocument()
            await waitFor(() => expect(select.value).toBe('2'))
            expect(dashboardQueries).toEqual([null])
        })

        test('switching on shows them and reloads dashboard data including them', async () => {
            const user = userEvent.setup()
            renderDashboard()

            await user.click(await screen.findByRole('switch', { name: /include seasons without/i }))

            expect(await screen.findByRole('option', { name: 'Goals Only' })).toBeInTheDocument()
            await waitFor(() => expect(dashboardQueries).toContain('true'))
            expect(localStorage.getItem('dashboardIncludeNoPointsSeasons')).toBe('true')
        })

        test('switching off while a season without points is selected falls back to the latest season with points', async () => {
            localStorage.setItem('dashboardIncludeNoPointsSeasons', 'true')
            const user = userEvent.setup()
            renderDashboard()

            const select = await screen.findByRole('combobox', { name: /select season/i }) as HTMLSelectElement
            await waitFor(() => expect(select.value).toBe('3'))

            await user.click(screen.getByRole('switch', { name: /include seasons without/i }))

            await waitFor(() => expect(select.value).toBe('2'))
            expect(screen.queryByRole('option', { name: 'Goals Only' })).not.toBeInTheDocument()
        })
    })
})
