import { rest } from 'msw'

const BASE = 'http://localhost:5000'

// --------------- Fixture data ---------------

const mockUsers = [
    { id: 1, name: 'Player One', isActive: true },
    { id: 2, name: 'Player Two', isActive: false },
]

const mockSeasonUsers = [{ ...mockUsers[0], position: null, isActiveInSeason: true }]

const mockLoginUsers = [
    { id: 'login-1', email: 'player.one@test.com', alias: null, userId: 1, isActive: true, roles: ['User'] },
    { id: 'login-2', email: 'player.two@test.com', alias: null, userId: 2, isActive: false, roles: ['User'] },
]

const mockTeams = [
    { id: 1, name: 'Boston Bruins', shortName: 'BOS', leagueType: 'NHL' },
    { id: 2, name: 'Edmonton Oilers', shortName: 'EDM', leagueType: 'NHL' },
]

const mockSeasons = [
    {
        id: 1,
        name: '2023-24',
        hostedTeamId: 1,
        hostedTeamName: 'Boston Bruins',
        startedOn: '2023-10-01T00:00:00',
        status: 'Active',
        parentSeasonId: null,
        leagueType: 'NHL',
    },
    {
        id: 2,
        name: '2024-25',
        hostedTeamId: 2,
        hostedTeamName: 'Edmonton Oilers',
        startedOn: '2024-10-01T00:00:00',
        status: 'Upcoming',
        parentSeasonId: null,
        leagueType: 'NHL',
    },
]

const mockSeasonDetail = {
    ...mockSeasons[0],
    users: mockSeasonUsers,
}

const mockPositionWheelState = {
    previousSeasonId: null,
    previousSeasonName: null,
    order: [],
    currentSpinnerUserId: null,
    availablePositions: ['LW', 'C', 'RW', 'LD', 'RD'],
    randomOrder: false,
}

const mockMatches = [
    {
        id: 10,
        seasonId: 1,
        matchNumber: 1,
        homeTeamId: 1,
        homeTeamName: 'Boston Bruins',
        awayTeamId: 2,
        awayTeamName: 'Edmonton Oilers',
        homeScore: 3,
        awayScore: 2,
        matchDate: '2023-10-15T00:00:00',
        completionType: 1,
    },
]

const mockUserMatchesForMatch = [
    { id: 1, userId: 1, userName: 'Player One', matchId: 10, seasonId: 1 },
]

const mockAggregatedUserMatches = [
    { id: 2, userId: 1, userName: 'Player One', matchId: null, seasonId: 1 },
]

const mockPoints = [
    { id: 1, userMatchId: 1, pointReasonId: 1, pointReasonName: 'Penalty', pointType: 'Negative', count: 1 },
    { id: 2, userMatchId: 1, pointReasonId: 2, pointReasonName: 'Scoring 10 Goals', pointType: 'Positive', count: 2 },
]

const mockGoals = [
    { id: 1, userMatchId: 1, rosterPlayerId: 1, playerFirstName: 'Connor', playerSurname: 'McDavid', count: 1 },
]

const mockPenalties: object[] = []

const mockFights = [
    { id: 1, userMatchId: 1, rosterPlayerId: 2, playerFirstName: 'Tom', playerSurname: 'Wilson', outcome: 'Won' },
]

const mockSeasonStats = [
    { userId: 1, userName: 'Player One', totalPlus: 5, totalMinus: 3, earnings: 0.75, bettingBalance: 0 },
]

const mockSeasonTotals = {
    usersData: [
        {
            seasonId: 1,
            usersData: [
                { userId: 1, totalPlus: 5, totalMinus: 3, totalGoals: 3, totalPenalties: 3, earnings: 0.75, bettingBalance: 0, gamesPlayed: 2 },
            ],
        },
        {
            seasonId: 2,
            usersData: [
                { userId: 1, totalPlus: 4, totalMinus: 1, totalGoals: 2, totalPenalties: 1, earnings: 0.75, bettingBalance: 0, gamesPlayed: 2 },
            ],
        },
    ],
    topRosterPlayers: [
        {
            seasonId: 1,
            topScorer: { name: 'Connor McDavid', count: 10 },
            topPenalty: { name: 'Connor McDavid', count: 3 },
            topPpScorer: null,
            topShScorer: null,
        },
        {
            seasonId: 2,
            topScorer: null,
            topPenalty: null,
            topPpScorer: null,
            topShScorer: null,
        },
    ],
}

const mockDashboardSeasonStats = [
    {
        seasonId: 1,
        userStats: [
            { userId: 1, totalPlus: 5, totalMinus: 3 },
            { userId: 2, totalPlus: 2, totalMinus: 7 },
        ],
    },
    {
        seasonId: 2,
        userStats: [
            { userId: 1, totalPlus: 4, totalMinus: 1 },
        ],
    },
]

const mockTopScorer = {
    rosterPlayerId: 1,
    firstName: 'Connor',
    surname: 'McDavid',
    teamShortName: 'EDM',
    count: 10,
}

const mockTopPenalized = {
    rosterPlayerId: 1,
    firstName: 'Connor',
    surname: 'McDavid',
    teamShortName: 'EDM',
    count: 3,
}

const mockRosterScorers = [
    { rosterPlayerId: 1, firstName: 'Connor', surname: 'McDavid', teamShortName: 'EDM', count: 10 },
    { rosterPlayerId: 2, firstName: 'Nathan', surname: 'MacKinnon', teamShortName: 'COL', count: 8 },
    { rosterPlayerId: 3, firstName: 'David', surname: 'Pastrnak', teamShortName: 'BOS', count: 6 },
]

const mockRosterPenalized = [
    { rosterPlayerId: 4, firstName: 'Tiger', surname: 'Williams', teamShortName: 'VAN', count: 7 },
    { rosterPlayerId: 5, firstName: 'Zdeno', surname: 'Chara', teamShortName: 'BOS', count: 5 },
]

const mockRosterScorersByUser = [
    {
        rosterPlayerId: 1,
        seasonId: 1,
        firstName: 'Connor',
        surname: 'McDavid',
        teamShortName: 'EDM',
        totalCount: 10,
        userCounts: [{ userId: 1, userName: 'Player One', count: 10 }],
    },
    {
        rosterPlayerId: 2,
        seasonId: 2,
        firstName: 'Nathan',
        surname: 'MacKinnon',
        teamShortName: 'COL',
        totalCount: 8,
        userCounts: [{ userId: 1, userName: 'Player One', count: 8 }],
    },
]

const mockRosterPenalizedByUser = [
    {
        rosterPlayerId: 4,
        seasonId: 1,
        firstName: 'Tiger',
        surname: 'Williams',
        teamShortName: 'VAN',
        totalCount: 7,
        userCounts: [{ userId: 1, userName: 'Player One', count: 7 }],
    },
    {
        rosterPlayerId: 5,
        seasonId: 2,
        firstName: 'Zdeno',
        surname: 'Chara',
        teamShortName: 'BOS',
        totalCount: 5,
        userCounts: [{ userId: 1, userName: 'Player One', count: 5 }],
    },
]

const mockWeekGroups = [
    {
        weekNumber: 1,
        totalPlus: 6,
        totalMinus: 3,
        matches: [
            {
                matchId: 10,
                weekNumber: 1,
                matchDate: '2023-10-15T00:00:00',
                homeTeamId: 1,
                homeTeamName: 'Boston Bruins',
                homeTeamShortName: 'BOS',
                awayTeamId: 2,
                awayTeamName: 'Edmonton Oilers',
                awayTeamShortName: 'EDM',
                homeScore: 3,
                awayScore: 2,
                completionType: 1,
            },
        ],
    },
]

const mockRosterPlayers = [
    {
        id: 1,
        firstName: 'Connor',
        surname: 'McDavid',
        position: 'C',
        teamId: 2,
        teamName: 'Edmonton Oilers',
        teamShortName: 'EDM',
        seasonId: 1,
        isActive: true,
    },
]

const mockPointReasons = [
    { id: 1, name: 'Penalty', pointType: 'Negative', isActive: true },
    { id: 2, name: 'Scoring 10 Goals', pointType: 'Positive', isActive: true },
    { id: 17, name: 'Shorthanded Goal', pointType: 'Neutral', isActive: true },
]

const mockMoneyConfigCurrent = {
    id: 1,
    negativePointValue: 0.5,
    positivePointValue: 0.25,
    effectiveFrom: '2023-01-01T00:00:00',
}

const mockMoneyConfigHistory = [
    mockMoneyConfigCurrent,
    {
        id: 2,
        negativePointValue: 0.4,
        positivePointValue: 0.2,
        effectiveFrom: '2022-01-01T00:00:00',
    },
]

const mockExpenses = [
    { id: 1, description: 'Pizza party', amount: 50.0, date: '2023-10-05T00:00:00' },
    { id: 2, description: 'Trophy', amount: 30.0, date: '2023-10-10T00:00:00' },
]

// --------------- Handlers ---------------

export const handlers = [
    // Release notes gate
    rest.get(`${BASE}/api/stats/last-played-date`, (_req, res, ctx) =>
        res(ctx.json({ lastPlayedDate: null, previousPlayedDate: null })),
    ),
    rest.get(`${BASE}/api/auth/release-notes/seen`, (_req, res, ctx) =>
        res(ctx.json({ lastSeenId: null })),
    ),
    rest.put(`${BASE}/api/auth/release-notes/seen`, (_req, res, ctx) => res(ctx.status(204))),

    // Auth
    rest.post(`${BASE}/api/auth/login`, async (req, res, ctx) => {
        const body = await req.json() as { identifier?: string; email?: string; password: string }
        const id = body.identifier ?? body.email
        if (id === 'admin@test.com' && body.password === 'Admin123!') {
            return res(ctx.json({ token: 'fake-jwt-token' }))
        }
        if (id === 'deactivated@test.com') {
            return res(ctx.status(403), ctx.json({ error: 'AccountDeactivated' }))
        }
        return res(ctx.status(401))
    }),

    rest.get(`${BASE}/api/auth/me`, (_req, res, ctx) => {
        return res(ctx.json({ id: 'user-1', email: 'admin@test.com' }))
    }),

    // Users
    rest.get(`${BASE}/api/users`, (_req, res, ctx) => {
        return res(ctx.json(mockUsers))
    }),

    rest.get(`${BASE}/api/users/:id`, (req, res, ctx) => {
        const user = mockUsers.find((u) => u.id === Number(req.params.id))
        return user ? res(ctx.json(user)) : res(ctx.status(404))
    }),

    rest.post(`${BASE}/api/users`, async (req, res, ctx) => {
        const body = await req.json() as { name: string }
        return res(ctx.status(201), ctx.json({ id: 99, name: body.name, isActive: true }))
    }),

    rest.put(`${BASE}/api/users/:id`, async (req, res, ctx) => {
        const body = await req.json() as { name: string; isActive: boolean }
        return res(ctx.json({ id: Number(req.params.id), name: body.name, isActive: body.isActive }))
    }),

    rest.delete(`${BASE}/api/users/:id`, (_req, res, ctx) => {
        return res(ctx.status(204))
    }),

    rest.put(`${BASE}/api/users/:id/reactivate`, (_req, res, ctx) => {
        return res(ctx.status(204))
    }),

    // Auth: login/identity management (LoginUser)
    rest.get(`${BASE}/api/auth/users`, (_req, res, ctx) => {
        return res(ctx.json(mockLoginUsers))
    }),

    rest.post(`${BASE}/api/auth/users`, async (req, res, ctx) => {
        const body = await req.json() as { email?: string; alias?: string; userId?: number }
        return res(
            ctx.status(201),
            ctx.json({ id: 'login-99', email: body.email ?? null, alias: body.alias ?? null, userId: body.userId ?? null, isActive: true, roles: [] }),
        )
    }),

    rest.post(`${BASE}/api/auth/users/:loginId/change-password`, (_req, res, ctx) => {
        return res(ctx.status(204))
    }),

    rest.delete(`${BASE}/api/auth/users/:loginId`, (_req, res, ctx) => {
        return res(ctx.status(204))
    }),

    rest.put(`${BASE}/api/auth/users/:loginId/roles`, async (req, res, ctx) => {
        const body = await req.json() as { roles: string[] }
        return res(ctx.json({ id: req.params.loginId, roles: body.roles }))
    }),

    // Teams
    rest.get(`${BASE}/api/teams`, (_req, res, ctx) => {
        return res(ctx.json(mockTeams))
    }),

    rest.post(`${BASE}/api/teams`, async (req, res, ctx) => {
        const body = await req.json() as { name: string; shortName: string; leagueType?: string }
        return res(
            ctx.status(201),
            ctx.json({ id: 99, name: body.name, shortName: body.shortName, leagueType: body.leagueType ?? 'NHL' }),
        )
    }),

    rest.put(`${BASE}/api/teams/:id`, async (req, res, ctx) => {
        const body = await req.json() as { name: string; shortName: string; leagueType?: string }
        return res(
            ctx.json({ id: Number(req.params.id), name: body.name, shortName: body.shortName, leagueType: body.leagueType ?? 'NHL' }),
        )
    }),

    rest.delete(`${BASE}/api/teams/:id`, (_req, res, ctx) => {
        return res(ctx.status(204))
    }),

    // Seasons
    rest.get(`${BASE}/api/seasons`, (_req, res, ctx) => {
        return res(ctx.json(mockSeasons))
    }),

    rest.get(`${BASE}/api/seasons/:id`, (req, res, ctx) => {
        if (Number(req.params.id) === 1) return res(ctx.json(mockSeasonDetail))
        return res(ctx.status(404))
    }),

    rest.post(`${BASE}/api/seasons`, async (req, res, ctx) => {
        const body = await req.json() as { name: string; startedOn: string; leagueType?: string }
        return res(
            ctx.status(201),
            ctx.json({
                id: 99,
                name: body.name,
                hostedTeamId: null,
                hostedTeamName: null,
                startedOn: body.startedOn,
                status: null,
                parentSeasonId: null,
                leagueType: body.leagueType ?? 'NHL',
            }),
        )
    }),

    rest.put(`${BASE}/api/seasons/:id`, async (req, res, ctx) => {
        const body = await req.json() as { name: string; startedOn: string; leagueType?: string }
        return res(
            ctx.json({
                id: Number(req.params.id),
                name: body.name,
                hostedTeamId: null,
                hostedTeamName: null,
                startedOn: body.startedOn,
                status: null,
                parentSeasonId: null,
                leagueType: body.leagueType ?? 'NHL',
            }),
        )
    }),

    rest.delete(`${BASE}/api/seasons/:id`, (_req, res, ctx) => {
        return res(ctx.status(204))
    }),

    rest.post(`${BASE}/api/seasons/:id/users/:userId`, (req, res, ctx) => {
        return res(ctx.json({ ...mockSeasonDetail, id: Number(req.params.id) }))
    }),

    rest.delete(`${BASE}/api/seasons/:id/users/:userId`, (_req, res, ctx) => {
        return res(ctx.status(204))
    }),

    rest.put(`${BASE}/api/seasons/:id/users/:userId/position`, (req, res, ctx) => {
        return res(ctx.json({ ...mockSeasonDetail, id: Number(req.params.id) }))
    }),

    rest.get(`${BASE}/api/seasons/:id/position-wheel`, (_req, res, ctx) => {
        return res(ctx.json(mockPositionWheelState))
    }),

    rest.post(`${BASE}/api/seasons/:id/position-wheel/spin`, (_req, res, ctx) => {
        return res(ctx.json({ userId: 1, position: 'C', state: { ...mockPositionWheelState, currentSpinnerUserId: null } }))
    }),

    rest.post(`${BASE}/api/seasons/:id/position-wheel/reset`, (_req, res, ctx) => {
        return res(ctx.json(mockPositionWheelState))
    }),

    // Roster
    rest.get(`${BASE}/api/seasons/:seasonId/roster`, (req, res, ctx) => {
        if (Number(req.params.seasonId) === 1) return res(ctx.json(mockRosterPlayers))
        return res(ctx.json([]))
    }),

    rest.post(`${BASE}/api/seasons/:seasonId/roster`, async (req, res, ctx) => {
        const body = await req.json() as { firstName: string; surname: string }
        return res(
            ctx.status(201),
            ctx.json({
                id: 99,
                firstName: body.firstName,
                surname: body.surname,
                position: null,
                teamId: 1,
                teamName: 'Boston Bruins',
                teamShortName: 'BOS',
                seasonId: Number(req.params.seasonId),
                isActive: true,
            }),
        )
    }),

    rest.put(`${BASE}/api/seasons/:seasonId/roster/:id`, async (req, res, ctx) => {
        const body = await req.json() as { firstName: string; surname: string; isActive: boolean }
        return res(
            ctx.json({
                id: Number(req.params.id),
                firstName: body.firstName,
                surname: body.surname,
                position: null,
                teamId: 1,
                teamName: 'Boston Bruins',
                teamShortName: 'BOS',
                seasonId: Number(req.params.seasonId),
                isActive: body.isActive,
            }),
        )
    }),

    rest.delete(`${BASE}/api/seasons/:seasonId/roster/:id`, (_req, res, ctx) => {
        return res(ctx.status(204))
    }),

    rest.post(`${BASE}/api/seasons/:seasonId/roster/import`, async (_req, res, ctx) => {
        return res(ctx.json({ imported: 2, errors: [] }))
    }),

    rest.post(`${BASE}/api/seasons/:seasonId/roster/copy/:sourceSeasonId`, (_req, res, ctx) => {
        return res(ctx.json(mockRosterPlayers))
    }),

    // Point Reasons
    rest.get(`${BASE}/api/pointreasons`, (_req, res, ctx) => {
        return res(ctx.json(mockPointReasons))
    }),

    rest.post(`${BASE}/api/pointreasons`, async (req, res, ctx) => {
        const body = await req.json() as { name: string; pointType: string }
        return res(ctx.status(201), ctx.json({ id: 99, name: body.name, pointType: body.pointType, isActive: true }))
    }),

    rest.put(`${BASE}/api/pointreasons/:id`, async (req, res, ctx) => {
        const body = await req.json() as { name: string; pointType: string; isActive: boolean }
        return res(ctx.json({ id: Number(req.params.id), ...body }))
    }),

    rest.delete(`${BASE}/api/pointreasons/:id`, (_req, res, ctx) => {
        return res(ctx.status(204))
    }),

    // Money Config
    rest.get(`${BASE}/api/moneyconfig/current`, (_req, res, ctx) => {
        return res(ctx.json(mockMoneyConfigCurrent))
    }),

    rest.get(`${BASE}/api/moneyconfig/history`, (_req, res, ctx) => {
        return res(ctx.json(mockMoneyConfigHistory))
    }),

    rest.post(`${BASE}/api/moneyconfig`, async (req, res, ctx) => {
        const body = await req.json() as { negativePointValue: number; positivePointValue: number; effectiveFrom: string }
        return res(ctx.status(201), ctx.json({ id: 99, ...body }))
    }),

    // Expenses
    rest.get(`${BASE}/api/expenses`, (_req, res, ctx) => {
        return res(ctx.json(mockExpenses))
    }),

    rest.post(`${BASE}/api/expenses`, async (req, res, ctx) => {
        const body = await req.json() as { description?: string; amount: number; date: string }
        return res(ctx.status(201), ctx.json({ id: 99, description: body.description ?? null, amount: body.amount, date: body.date }))
    }),

    rest.put(`${BASE}/api/expenses/:id`, async (req, res, ctx) => {
        const body = await req.json() as { description?: string; amount: number; date: string }
        return res(ctx.json({ id: Number(req.params.id), description: body.description ?? null, amount: body.amount, date: body.date }))
    }),

    rest.delete(`${BASE}/api/expenses/:id`, (_req, res, ctx) => {
        return res(ctx.status(204))
    }),

    // ── Matches ──────────────────────────────────────────────────────────────

    rest.get(`${BASE}/api/seasons/:seasonId/matches/:matchId/usermatches`, (req, res, ctx) => {
        if (Number(req.params.matchId) === 10) return res(ctx.json(mockUserMatchesForMatch))
        return res(ctx.json([]))
    }),

    rest.get(`${BASE}/api/seasons/:seasonId/matches/:matchId/usermatches/details`, (req, res, ctx) => {
        if (Number(req.params.matchId) !== 10) return res(ctx.json([]))
        return res(ctx.json(mockUserMatchesForMatch.map((um) => ({
            userMatch: um,
            points: um.id === 1 ? mockPoints : [],
            goals: um.id === 1 ? mockGoals : [],
            penalties: um.id === 1 ? mockPenalties : [],
            fights: um.id === 1 ? mockFights : [],
        }))))
    }),

    rest.post(`${BASE}/api/seasons/:seasonId/matches/:matchId/usermatches/initialize`, (_req, res, ctx) => {
        return res(ctx.json({ created: 1 }))
    }),

    rest.post(`${BASE}/api/seasons/:seasonId/matches/:matchId/usermatches`, async (req, res, ctx) => {
        const body = await req.json() as { userId: number }
        return res(
            ctx.status(201),
            ctx.json({ id: 99, userId: body.userId, userName: 'Player One', matchId: Number(req.params.matchId), seasonId: Number(req.params.seasonId) }),
        )
    }),

    rest.get(`${BASE}/api/seasons/:seasonId/matches/playoff-status`, (_req, res, ctx) => {
        return res(ctx.json({
            lastRound: null,
            hostedWins: 0,
            opponentWins: 0,
            seriesDecided: false,
            hostedTeamWon: false,
            canCreateNextSeries: false,
            nextRound: null,
        }))
    }),

    rest.get(`${BASE}/api/admin/seasons/:seasonId/odds-status`, (_req, res, ctx) => {
        return res(ctx.json({
            inProgress: false,
            pending: 0,
            completed: 0,
            failed: 0,
            pendingMatchIds: [],
            completedMatchIds: [],
            startedAt: null,
            lastError: null,
        }))
    }),

    rest.get(`${BASE}/api/seasons/:seasonId/matches/:id`, (req, res, ctx) => {
        const match = mockMatches.find((m) => m.id === Number(req.params.id))
        return match ? res(ctx.json(match)) : res(ctx.status(404))
    }),

    rest.get(`${BASE}/api/seasons/:seasonId/matches`, (_req, res, ctx) => {
        return res(ctx.json(mockMatches))
    }),

    rest.post(`${BASE}/api/seasons/:seasonId/matches/batch`, async (req, res, ctx) => {
        const body = await req.json() as { homeTeamId: number; awayTeamId: number }[]
        const created = body.map((b, i) => ({
            id: 100 + i,
            seasonId: Number(req.params.seasonId),
            matchNumber: i + 1,
            homeTeamId: b.homeTeamId,
            awayTeamId: b.awayTeamId,
            homeScore: 0,
            awayScore: 0,
            matchDate: null,
            completionType: 0,
            homeTeamName: null,
            awayTeamName: null,
        }))
        return res(ctx.json(created))
    }),

    rest.post(`${BASE}/api/seasons/:seasonId/matches`, async (req, res, ctx) => {
        const body = await req.json() as { homeTeamId: number; awayTeamId: number }
        return res(
            ctx.status(201),
            ctx.json({ id: 99, seasonId: Number(req.params.seasonId), matchNumber: 1, ...body, homeScore: 0, awayScore: 0, matchDate: null, completionType: 0, homeTeamName: null, awayTeamName: null }),
        )
    }),

    rest.put(`${BASE}/api/seasons/:seasonId/matches/:id`, async (req, res, ctx) => {
        const body = await req.json() as { homeTeamId: number; awayTeamId: number; homeScore: number; awayScore: number; matchDate: string | null; completionType: number }
        return res(ctx.json({ id: Number(req.params.id), seasonId: Number(req.params.seasonId), matchNumber: 1, ...body, homeTeamName: null, awayTeamName: null }))
    }),

    rest.delete(`${BASE}/api/seasons/:seasonId/matches/:id`, (_req, res, ctx) => {
        return res(ctx.status(204))
    }),

    rest.post(`${BASE}/api/seasons/:seasonId/matches/:id/reset`, (req, res, ctx) => {
        const match = mockMatches.find((m) => m.id === Number(req.params.id))
        if (!match) return res(ctx.status(404))
        return res(ctx.json({ ...match, homeScore: 0, awayScore: 0, matchDate: null, completionType: 0 }))
    }),

    // Match Events
    rest.get(`${BASE}/api/matches/:matchId/events`, (_req, res, ctx) => {
        return res(ctx.json([]))
    }),

    rest.post(`${BASE}/api/matches/:matchId/events`, async (req, res, ctx) => {
        const body = (await req.json()) as Record<string, unknown>
        return res(
            ctx.status(201),
            ctx.json({
                id: 101,
                matchId: Number(req.params.matchId),
                orderIndex: 1,
                ...body,
                createdAt: new Date().toISOString(),
            }),
        )
    }),

    rest.put(`${BASE}/api/matches/:matchId/events/reorder`, async (_req, res, ctx) => {
        return res(ctx.status(204))
    }),

    rest.delete(`${BASE}/api/matches/:matchId/events/:id`, (_req, res, ctx) => {
        return res(ctx.status(204))
    }),

    rest.post(`${BASE}/api/matches/:matchId/events/end-shootout`, (req, res, ctx) => {
        return res(ctx.json({ id: Number(req.params.matchId), completionType: 3 }))
    }),

    // ── Season Stats ──────────────────────────────────────────────────────────
    // NOTE: more-specific paths first so they don't get swallowed by the generic :id handler

    rest.get(`${BASE}/api/seasons/:seasonId/stats/weekly`, (req, res, ctx) => {
        if (Number(req.params.seasonId) === 1) return res(ctx.json(mockWeekGroups))
        return res(ctx.json([]))
    }),

    rest.get(`${BASE}/api/seasons/:seasonId/stats/top-scorers`, (req, res, ctx) => {
        if (Number(req.params.seasonId) === 1) return res(ctx.json(mockTopScorer))
        return res(ctx.status(204))
    }),

    rest.get(`${BASE}/api/seasons/:seasonId/stats/top-penalized`, (req, res, ctx) => {
        if (Number(req.params.seasonId) === 1) return res(ctx.json(mockTopPenalized))
        return res(ctx.status(204))
    }),

    rest.get(`${BASE}/api/seasons/:seasonId/stats/frequent-players`, (_req, res, ctx) => {
        return res(ctx.json([]))
    }),

    rest.get(`${BASE}/api/seasons/:seasonId/stats/roster-scorers`, (req, res, ctx) => {
        if (Number(req.params.seasonId) === 1) return res(ctx.json(mockRosterScorers))
        return res(ctx.json([]))
    }),

    rest.get(`${BASE}/api/seasons/:seasonId/stats/roster-penalized`, (req, res, ctx) => {
        if (Number(req.params.seasonId) === 1) return res(ctx.json(mockRosterPenalized))
        return res(ctx.json([]))
    }),

    rest.get(`${BASE}/api/seasons/:seasonId/stats/roster-scorers-by-user`, (req, res, ctx) => {
        if (Number(req.params.seasonId) === 1) return res(ctx.json(mockRosterScorersByUser))
        return res(ctx.json([]))
    }),

    rest.get(`${BASE}/api/seasons/:seasonId/stats/roster-penalized-by-user`, (req, res, ctx) => {
        if (Number(req.params.seasonId) === 1) return res(ctx.json(mockRosterPenalizedByUser))
        return res(ctx.json([]))
    }),

    rest.get(`${BASE}/api/seasons/:seasonId/stats`, (req, res, ctx) => {
        if (Number(req.params.seasonId) === 1) return res(ctx.json(mockSeasonStats))
        return res(ctx.json([]))
    }),

    rest.get(`${BASE}/api/stats/season`, (_req, res, ctx) => {
        return res(ctx.json(mockSeasonTotals))
    }),

    // ── Aggregated Season Data ────────────────────────────────────────────────

    rest.post(`${BASE}/api/users/:userId/seasons/:seasonId/aggregated-data`, async (req, res, ctx) => {
        const body = await req.json() as { userId: number; seasonId: number; totalPlus: number; totalMinus: number; matchesPlayed: number }
        return res(
            ctx.status(201),
            ctx.json({ id: 99, ...body }),
        )
    }),

    rest.get(`${BASE}/api/users/:userId/seasons/:seasonId/aggregated-data`, (req, res, ctx) => {
        if (Number(req.params.userId) === 1 && Number(req.params.seasonId) === 1) {
            return res(ctx.json([{ id: 99, userId: 1, seasonId: 1, totalPlus: 5, totalMinus: 3, matchesPlayed: 2 }]))
        }
        return res(ctx.json([]))
    }),

    rest.get(`${BASE}/api/seasons/:seasonId/aggregated-data`, (req, res, ctx) => {
        if (Number(req.params.seasonId) === 1) {
            return res(ctx.json([{ id: 99, userId: 1, seasonId: 1, totalPlus: 5, totalMinus: 3, matchesPlayed: 2 }]))
        }
        return res(ctx.json([]))
    }),

    rest.put(`${BASE}/api/users/:userId/seasons/:seasonId/aggregated-data`, async (req, res, ctx) => {
        const body = await req.json() as { userId: number; seasonId: number; totalPlus: number; totalMinus: number; matchesPlayed: number }
        return res(ctx.json({ id: 99, ...body }))
    }),

    rest.delete(`${BASE}/api/users/:userId/seasons/:seasonId/aggregated-data`, (_req, res, ctx) => {
        return res(ctx.status(204))
    }),

    // ── UserMatch resource ────────────────────────────────────────────────────

    rest.get(`${BASE}/api/usermatches/:id`, (req, res, ctx) => {
        const um = mockUserMatchesForMatch.find((u) => u.id === Number(req.params.id))
            ?? mockAggregatedUserMatches.find((u) => u.id === Number(req.params.id))
        return um ? res(ctx.json(um)) : res(ctx.status(404))
    }),

    rest.delete(`${BASE}/api/usermatches/:id`, (_req, res, ctx) => {
        return res(ctx.status(204))
    }),

    // ── UserMatch Points ──────────────────────────────────────────────────────

    rest.get(`${BASE}/api/usermatches/:userMatchId/points`, (req, res, ctx) => {
        if (Number(req.params.userMatchId) === 1) return res(ctx.json(mockPoints))
        return res(ctx.json([]))
    }),

    rest.post(`${BASE}/api/usermatches/:userMatchId/points`, async (req, res, ctx) => {
        const body = await req.json() as { pointReasonId: number; count: number }
        return res(
            ctx.status(201),
            ctx.json({ id: 99, userMatchId: Number(req.params.userMatchId), pointReasonId: body.pointReasonId, pointReasonName: 'Penalty', pointType: 'Negative', count: body.count }),
        )
    }),

    rest.put(`${BASE}/api/usermatches/:userMatchId/points/:pointId`, async (req, res, ctx) => {
        const body = await req.json() as { pointReasonId: number; count: number }
        return res(ctx.json({ id: Number(req.params.pointId), userMatchId: Number(req.params.userMatchId), ...body, pointReasonName: 'Penalty', pointType: 'Negative' }))
    }),

    rest.delete(`${BASE}/api/usermatches/:userMatchId/points/:pointId`, (_req, res, ctx) => {
        return res(ctx.status(204))
    }),

    // ── UserMatch Goals ───────────────────────────────────────────────────────

    rest.get(`${BASE}/api/usermatches/:userMatchId/goals`, (req, res, ctx) => {
        if (Number(req.params.userMatchId) === 1) return res(ctx.json(mockGoals))
        return res(ctx.json([]))
    }),

    rest.post(`${BASE}/api/usermatches/:userMatchId/goals`, async (req, res, ctx) => {
        const body = await req.json() as { rosterPlayerId: number; count: number }
        return res(
            ctx.status(201),
            ctx.json({ id: 99, userMatchId: Number(req.params.userMatchId), rosterPlayerId: body.rosterPlayerId, playerFirstName: 'Connor', playerSurname: 'McDavid', count: body.count }),
        )
    }),

    rest.put(`${BASE}/api/usermatches/:userMatchId/goals/:goalId`, async (req, res, ctx) => {
        const body = await req.json() as { rosterPlayerId: number; count: number }
        return res(ctx.json({ id: Number(req.params.goalId), userMatchId: Number(req.params.userMatchId), ...body, playerFirstName: 'Connor', playerSurname: 'McDavid' }))
    }),

    rest.delete(`${BASE}/api/usermatches/:userMatchId/goals/:goalId`, (_req, res, ctx) => {
        return res(ctx.status(204))
    }),

    // ── UserMatch Penalties ───────────────────────────────────────────────────

    rest.get(`${BASE}/api/usermatches/:userMatchId/penalties`, (req, res, ctx) => {
        if (Number(req.params.userMatchId) === 1) return res(ctx.json(mockPenalties))
        return res(ctx.json([]))
    }),

    rest.post(`${BASE}/api/usermatches/:userMatchId/penalties`, async (req, res, ctx) => {
        const body = await req.json() as { rosterPlayerId: number; count: number }
        return res(
            ctx.status(201),
            ctx.json({ id: 99, userMatchId: Number(req.params.userMatchId), rosterPlayerId: body.rosterPlayerId, playerFirstName: 'Connor', playerSurname: 'McDavid', count: body.count }),
        )
    }),

    rest.put(`${BASE}/api/usermatches/:userMatchId/penalties/:penaltyId`, async (req, res, ctx) => {
        const body = await req.json() as { rosterPlayerId: number; count: number }
        return res(ctx.json({ id: Number(req.params.penaltyId), userMatchId: Number(req.params.userMatchId), ...body, playerFirstName: 'Connor', playerSurname: 'McDavid' }))
    }),

    rest.delete(`${BASE}/api/usermatches/:userMatchId/penalties/:penaltyId`, (_req, res, ctx) => {
        return res(ctx.status(204))
    }),

    // ── UserMatch Fights ──────────────────────────────────────────────────────

    rest.get(`${BASE}/api/usermatches/:userMatchId/fights`, (req, res, ctx) => {
        if (Number(req.params.userMatchId) === 1) return res(ctx.json(mockFights))
        return res(ctx.json([]))
    }),

    rest.post(`${BASE}/api/usermatches/:userMatchId/fights`, async (req, res, ctx) => {
        const body = await req.json() as { rosterPlayerId: number; outcome: string }
        return res(
            ctx.status(201),
            ctx.json({ id: 99, userMatchId: Number(req.params.userMatchId), rosterPlayerId: body.rosterPlayerId, playerFirstName: 'Connor', playerSurname: 'McDavid', outcome: body.outcome }),
        )
    }),

    rest.delete(`${BASE}/api/usermatches/:userMatchId/fights/:fightId`, (_req, res, ctx) => {
        return res(ctx.status(204))
    }),

    // ── User Season Totals ────────────────────────────────────────────────────

    rest.get(`${BASE}/api/seasons/:seasonId/stats/user-totals`, (req, res, ctx) => {
        if (Number(req.params.seasonId) === 1) {
            return res(ctx.json([
                { userId: 1, userName: 'Player One', totalGoals: 3, totalPenalties: 1 },
            ]))
        }
        return res(ctx.json([]))
    }),

    // ── Payouts ───────────────────────────────────────────────────────────────

    rest.get(`${BASE}/api/seasons/:seasonId/payouts`, (_req, res, ctx) => {
        return res(ctx.json([]))
    }),

    rest.post(`${BASE}/api/seasons/:seasonId/payouts`, async (req, res, ctx) => {
        const body = await req.json() as { userId: number; amount: number; paidOn: string }
        return res(
            ctx.status(201),
            ctx.json({
                id: 99,
                userId: body.userId,
                userName: 'Player One',
                seasonId: Number(req.params.seasonId),
                amount: body.amount,
                paidOn: body.paidOn,
            }),
        )
    }),

    rest.put(`${BASE}/api/seasons/:seasonId/payouts/:id`, async (req, res, ctx) => {
        const body = await req.json() as { amount: number; paidOn: string }
        return res(
            ctx.json({
                id: Number(req.params.id),
                userId: 1,
                userName: 'Player One',
                seasonId: Number(req.params.seasonId),
                amount: body.amount,
                paidOn: body.paidOn,
            }),
        )
    }),

    rest.delete(`${BASE}/api/seasons/:seasonId/payouts/:id`, (_req, res, ctx) => {
        return res(ctx.status(204))
    }),

    // ── Global Stats ──────────────────────────────────────────────────────────

    rest.get(`${BASE}/api/stats/dashboard`, (_req, res, ctx) => {
        return res(ctx.json({
            seasonStats: mockDashboardSeasonStats,
            earningsBySeason: [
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
            ],
            trendData: [
                {
                    label: 'Week 1',
                    totalPeriodMatches: 82,
                    users: [{ userId: 1, userName: 'Player One', totalPlus: 2, totalMinus: 1, matchesPlayed: 1 }],
                },
                {
                    label: 'Week 2',
                    totalPeriodMatches: 82,
                    users: [{ userId: 1, userName: 'Player One', totalPlus: 3, totalMinus: 2, matchesPlayed: 1 }],
                },
            ],
            rosterScorers: mockRosterScorersByUser,
            rosterPenalized: mockRosterPenalizedByUser,
            allTimeStats: [
                { userId: 1, totalPlus: 9, totalMinus: 4 },
                { userId: 2, totalPlus: 2, totalMinus: 7 },
            ],
            allTimeEarnings: {
                userEarnings: [{ userId: 1, earnings: 0.75 }],
                totalCollected: 0.75,
                canBeCollected: 0.75,
                totalExpenses: 80.0,
            },
            allTimePlusMinusTrend: [
                {
                    seasonName: '2023-24',
                    label: '2023-24',
                    totalPeriodMatches: 82,
                    users: [{ userId: 1, userName: 'Player One', totalPlus: 5, totalMinus: 3, matchesPlayed: 10 }],
                },
                {
                    seasonName: '2024-25',
                    label: '2024-25',
                    totalPeriodMatches: 82,
                    users: [{ userId: 1, userName: 'Player One', totalPlus: 7, totalMinus: 2, matchesPlayed: 9 }],
                },
            ],
            allTimeRosterScorers: [
                {
                    rosterPlayerId: 1,
                    firstName: 'Connor',
                    surname: 'McDavid',
                    totalCount: 10,
                    userCounts: [{ userId: 1, userName: 'Player One', count: 10 }],
                },
            ],
            allTimeRosterPenalized: [
                {
                    rosterPlayerId: 4,
                    firstName: 'Tiger',
                    surname: 'Williams',
                    totalCount: 7,
                    userCounts: [{ userId: 1, userName: 'Player One', count: 7 }],
                },
            ],
            bettingBalanceTrend: [],
            allTimeBettingBalanceTrend: [],
            betDeltaTrend: [],
            allTimeBetDeltaTrend: [],
            plusMinusTrendBySeason: [
                {
                    seasonId: 1,
                    trendData: [
                        { label: 'Week 1', totalPeriodMatches: 82, users: [{ userId: 1, userName: 'Player One', totalPlus: 2, totalMinus: 1, matchesPlayed: 1 }] },
                    ],
                },
                {
                    seasonId: 2,
                    trendData: [
                        { label: 'Week 1', totalPeriodMatches: 82, users: [{ userId: 1, userName: 'Player One', totalPlus: 3, totalMinus: 2, matchesPlayed: 1 }] },
                    ],
                },
            ],
            bettingTrendsBySeason: [
                { seasonId: 1, bettingBalanceTrend: [], betDeltaTrend: [] },
                { seasonId: 2, bettingBalanceTrend: [], betDeltaTrend: [] },
            ],
        }))
    }),

    rest.get(`${BASE}/api/stats/financial-stats`, (_req, res, ctx) => {
        return res(ctx.json({
            totalCollected: 0.75,
            totalExpenses: 80.0,
            canBeCollected: 0,
            totalEarnings: 0.75,
            expenses: mockExpenses,
            financesByUser: [
                { userId: 1, totalPluses: 5, totalMinuses: 3, collected: 0.75, totalEarnings: 0.75, canBeCollected: 0, bettingBalance: 0, stakes: 0, betWins: 0, betLosses: 0, negativeCash: 1.50 },
            ],
        }))
    }),

    rest.get(`${BASE}/api/stats/earnings-by-season`, (_req, res, ctx) => {
        return res(ctx.json([
            {
                seasonId: 1,
                seasonName: '2023-24',
                users: [
                    { userId: 1, userName: 'Player One', earnings: 0.50 },
                    { userId: 2, userName: 'Player Two', earnings: 1.25 },
                ],
            },
            {
                seasonId: 2,
                seasonName: '2024-25',
                users: [
                    { userId: 1, userName: 'Player One', earnings: 0.25 },
                ],
            },
        ]))
    }),

    rest.get(`${BASE}/api/stats/plus-minus`, (_req, res, ctx) => {
        return res(ctx.json(mockSeasonStats))
    }),

    rest.get(`${BASE}/api/stats/plus-minus-trend`, (_req, res, ctx) => {
        return res(ctx.json([
            {
                label: '2023-24',
                users: [{ userId: 1, userName: 'Player One', totalPlus: 5, totalMinus: 3 }],
            },
            {
                label: '2024-25',
                users: [{ userId: 1, userName: 'Player One', totalPlus: 7, totalMinus: 2 }],
            },
        ]))
    }),

    rest.get(`${BASE}/api/seasons/:seasonId/stats/plus-minus-trend-weekly`, (_req, res, ctx) => {
        return res(ctx.json([
            {
                label: 'Week 1',
                users: [{ userId: 1, userName: 'Player One', totalPlus: 2, totalMinus: 1 }],
            },
            {
                label: 'Week 2',
                users: [{ userId: 1, userName: 'Player One', totalPlus: 3, totalMinus: 2 }],
            },
        ]))
    }),

    // --- User Stats & Head-to-Head ---

    rest.get(`${BASE}/api/stats/users/:userId/point-reasons`, (_req, res, ctx) => {
        return res(ctx.json({
            userId: 1,
            userName: 'Player One',
            items: [
                { pointReasonId: 1, pointReasonName: 'Goal', pointType: 'Positive', totalCount: 5 },
                { pointReasonId: 2, pointReasonName: 'Penalty', pointType: 'Negative', totalCount: 2 },
            ],
        }))
    }),

    rest.get(`${BASE}/api/stats/users/:userId/match-history`, (_req, res, ctx) => {
        return res(ctx.json([
            {
                matchId: 1,
                matchDate: '2025-01-10T00:00:00',
                opponentName: 'Team B',
                opponentShortName: 'TB',
                homeScore: 3,
                awayScore: 1,
                isHome: true,
                totalPlus: 3,
                totalMinus: 1,
                goalCount: 1,
                penaltyCount: 0,
                seasonId: 1,
                seasonName: '2024-25',
            },
        ]))
    }),

    rest.get(`${BASE}/api/stats/head-to-head/:teamId`, (_req, res, ctx) => {
        return res(ctx.json([
            {
                matchId: 1,
                seasonId: 1,
                seasonName: '2024-25',
                matchDate: '2025-01-10T00:00:00',
                homeTeamName: 'Team A',
                homeTeamShortName: 'TA',
                awayTeamName: 'Team B',
                awayTeamShortName: 'TB',
                homeScore: 3,
                awayScore: 1,
                completionType: 0,
                userResults: [
                    { userId: 1, userName: 'Player One', totalPlus: 3, totalMinus: 1 },
                ],
            },
        ]))
    }),

    rest.get(`${BASE}/api/team-stats/hosted-teams`, (_req, res, ctx) => {
        return res(ctx.json([
            { id: 1, name: 'Boston Bruins', shortName: 'BOS' },
        ]))
    }),

    rest.get(`${BASE}/api/team-stats/opponents`, (_req, res, ctx) => {
        return res(ctx.json([
            { id: 2, name: 'Edmonton Oilers', shortName: 'EDM' },
        ]))
    }),

    rest.get(`${BASE}/api/team-stats/summary`, (_req, res, ctx) => {
        return res(ctx.json({
            hostedTeamId: 1,
            opponentTeamId: 2,
            matchesPlayed: 2,
            topScoringUser: { name: 'Player One', count: 3, pairedContributors: [{ name: 'John Scorer', count: 3 }] },
            topScoringPlayer: { name: 'John Scorer', count: 5, pairedContributors: [{ name: 'Player One', count: 3 }, { name: 'Player Two', count: 2 }] },
            topPenalizedUser: null,
            topPenalizedPlayer: null,
            topPlusUser: { name: 'Player One', count: 5, pairedContributors: [] },
            topMinusUser: { name: 'Player Two', count: 1, pairedContributors: [] },
            totalPlusPoints: 5,
            totalMinusPoints: 1,
            avgPlusPerMatch: 2.5,
            avgMinusPerMatch: 0.5,
            avgGoalsPerMatch: 1.5,
            avgPenaltiesPerMatch: 0,
        }))
    }),

    rest.get(`${BASE}/api/team-stats/matches`, (_req, res, ctx) => {
        return res(ctx.json([
            {
                matchId: 1,
                seasonId: 1,
                seasonName: '2023-24',
                matchDate: '2023-10-15T00:00:00',
                isHome: true,
                homeScore: 3,
                awayScore: 2,
                completionType: 'RegularTime',
            },
        ]))
    }),

    rest.get(`${BASE}/api/seasons/:seasonId/users`, (_req, res, ctx) => {
        return res(ctx.json([
            { id: 1, name: 'Player One', isActive: true },
            { id: 2, name: 'Player Two', isActive: true },
        ]))
    }),

    // Points Management
    rest.get(`${BASE}/api/admin/points`, (_req, res, ctx) => {
        return res(ctx.json({
            items: [
                { id: 1, userMatchId: 1, userName: 'Player One', matchNumber: 1, seasonName: '2023-24', pointReasonName: 'Penalty', pointType: 'Positive', count: 2, amount: 1.5, createdOn: '2024-01-01T00:00:00' },
                { id: 2, userMatchId: 2, userName: 'Player Two', matchNumber: 1, seasonName: '2023-24', pointReasonName: 'Own Goal', pointType: 'Negative', count: 1, amount: -0.5, createdOn: '2024-01-02T00:00:00' },
            ],
            total: 2,
            page: 1,
            size: 20,
        }))
    }),

    rest.put(`${BASE}/api/admin/points/bulk`, async (_req, res, ctx) => {
        return res(ctx.json([]))
    }),
]
