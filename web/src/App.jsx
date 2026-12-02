import { useEffect, useRef, useState } from 'react'
import './App.css'

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? '').trim().replace(/\/+$/, '')

function apiUrl(path) {
  return `${API_BASE_URL}${path}`
}

const RANKING_MODES = {
  closest_to_completion: {
    eyebrow: 'BACKLOG / NEAREST FINISH',
    title: 'Closest to completion',
    description: 'Ranks unfinished games by the share of core achievements you have earned.',
  },
  most_remaining_points: {
    eyebrow: 'BACKLOG / POINTS AVAILABLE',
    title: 'Most remaining points',
    description: 'Ranks unfinished games by how many achievement points remain.',
  },
  balanced_opportunities: {
    eyebrow: 'BACKLOG / BALANCED PICKS',
    title: 'Balanced opportunities',
    description: 'Combines points remaining with your progress through each game.',
  },
}

function getUsernameFromUrl() {
  return new URLSearchParams(window.location.search).get('username')?.trim() ?? ''
}

function getProfileUsernameFromPath() {
  const match = window.location.pathname.match(/^\/profiles\/([^/]+)\/?$/)
  if (!match) return ''

  try {
    return decodeURIComponent(match[1]).trim()
  } catch {
    return ''
  }
}

function formatCollectedAt(value) {
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date(value))
}

function formatPoints(value) {
  return value == null ? 'N/A' : new Intl.NumberFormat().format(value)
}

function formatMemberSince(value) {
  if (!value) return ''
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? value
    : new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(date)
}

function Avatar({ player, className = '' }) {
  const [failed, setFailed] = useState(false)
  const avatarPath = player?.avatar_path
  const avatarUrl = avatarPath?.startsWith('/')
    ? `https://retroachievements.org${avatarPath}`
    : avatarPath

  useEffect(() => setFailed(false), [avatarUrl])

  if (!avatarUrl || failed) {
    return <span className={`${className} avatar-fallback`} aria-hidden="true">RA</span>
  }

  return (
    <img
      className={className}
      src={avatarUrl}
      alt=""
      onError={() => setFailed(true)}
    />
  )
}

function PlayerDetails({ player, compact = false, headingId, label = 'RETROACHIEVEMENTS ACCOUNT' }) {
  return (
    <div className={`player-details${compact ? ' compact' : ''}`}>
      <Avatar player={player} className="player-avatar" />
      <div className="player-identity">
        <p className="eyebrow">{label}</p>
        <h2 id={headingId}>{player?.username || 'Loading player file'}</h2>
        <p className="player-motto">{player?.motto || 'No motto set.'}</p>
        {player?.member_since && <p className="player-member-since">Member since {formatMemberSince(player.member_since)}</p>}
      </div>
      <div className="player-stat-list">
        <div>
          <strong>{formatPoints(player?.total_points)}</strong>
          <span>HARDCORE POINTS</span>
        </div>
        <div>
          <strong>{formatPoints(player?.total_true_points)}</strong>
          <span>TRUE POINTS</span>
        </div>
      </div>
    </div>
  )
}

function App() {
  const [username, setUsername] = useState(
    () => getProfileUsernameFromPath() || getUsernameFromUrl(),
  )
  const [page, setPage] = useState(() =>
    getProfileUsernameFromPath() ? 'profile' : 'search',
  )
  const [profile, setProfile] = useState(null)
  const [rankingMode, setRankingMode] = useState('closest_to_completion')
  const [playerDetails, setPlayerDetails] = useState(null)
  const [candidate, setCandidate] = useState([])
  const [searched, setSearched] = useState(false)
  const [searchNotice, setSearchNotice] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [loadingMode, setLoadingMode] = useState('')
  const initialLoadStarted = useRef(false)
  const activeRanking = profile?.[rankingMode] ?? []
  const rankingDetails = RANKING_MODES[rankingMode]

  function navigateToProfile(targetUsername) {
    const path = `/profiles/${encodeURIComponent(targetUsername)}`
    if (window.location.pathname !== path) {
      window.history.pushState(null, '', path)
    }
    setPage('profile')
    setUsername(targetUsername)
  }

  function returnToSearch() {
    window.history.pushState(null, '', '/')
    setPage('search')
    setProfile(null)
    setPlayerDetails(null)
    setCandidate([])
    setSearched(false)
    setSearchNotice('')
    setError('')
  }

  async function loadProfile(searchUsername, navigateOnHit = true) {
    const normalizedUsername = searchUsername.trim()
    if (!normalizedUsername) return

    setUsername(normalizedUsername)
    setProfile(null)
    setPlayerDetails(null)
    setCandidate([])
    setSearched(false)
    setSearchNotice('')
    setError('')
    setLoading(true)
    setLoadingMode('search')
    try {
      const response = await fetch(
        apiUrl(`/api/profiles/${encodeURIComponent(normalizedUsername)}`),
      )

      if (response.status === 404) {
        setLoadingMode('lookup')
        const lookupResponse = await fetch(
          apiUrl(`/api/profiles/search?q=${encodeURIComponent(normalizedUsername)}`),
        )
        const lookupResult = await lookupResponse.json()
        if (!lookupResponse.ok) {
          throw new Error(lookupResult.detail || 'Players could not be found.')
        }
        setCandidate(lookupResult.candidates || [])
        setSearchNotice(lookupResult.warning || '')
        setSearched(true)
        return
      }

      const result = await response.json()
      if (!response.ok) {
        throw new Error(result.detail || 'The profile could not be loaded.')
      }

      if (navigateOnHit) navigateToProfile(result.username)
      setProfile(result)
      setPlayerDetails(result.player_profile || null)
    } catch (requestError) {
      setError(
        requestError instanceof TypeError
          ? 'Could not reach the Python API. Make sure the backend is running.'
          : requestError.message,
      )
    } finally {
      setLoading(false)
      setLoadingMode('')
    }
  }

  async function refreshProfile(targetUsername = username, openProfile = false, selectedPlayer = null) {
    const normalizedUsername = targetUsername.trim()
    if (!normalizedUsername) return

    setUsername(normalizedUsername)
    if (selectedPlayer) setPlayerDetails(selectedPlayer)
    setError('')
    setLoading(true)
    setLoadingMode('refresh')
    if (openProfile) navigateToProfile(normalizedUsername)

    try {
      const startResponse = await fetch(
        apiUrl(`/api/profiles/${encodeURIComponent(normalizedUsername)}/refresh`),
        { method: 'POST' },
      )
      let job = await startResponse.json()
      if (!startResponse.ok) {
        throw new Error(job.detail || 'The profile could not be updated.')
      }

      while (job.status === 'running') {
        await new Promise((resolve) => window.setTimeout(resolve, 1500))
        const statusResponse = await fetch(apiUrl(`/api/refresh-jobs/${job.job_id}`))
        job = await statusResponse.json()
        if (!statusResponse.ok) {
          throw new Error(job.detail || 'The refresh status could not be loaded.')
        }
      }
      if (job.status !== 'complete') {
        throw new Error(job.message || 'The profile could not be updated.')
      }

      const profileResponse = await fetch(
        apiUrl(`/api/profiles/${encodeURIComponent(normalizedUsername)}`),
      )
      const result = await profileResponse.json()
      if (!profileResponse.ok) {
        throw new Error(result.detail || 'The updated profile could not be loaded.')
      }
      setProfile(result)
      setPlayerDetails(result.player_profile || selectedPlayer || playerDetails)
      setCandidate([])
    } catch (requestError) {
      setError(
        requestError instanceof TypeError
          ? 'Could not reach the Python API. Make sure the backend is running.'
          : requestError.message,
      )
    } finally {
      setLoading(false)
      setLoadingMode('')
    }
  }

  useEffect(() => {
    if (!initialLoadStarted.current) {
      initialLoadStarted.current = true
      const initialProfileUsername = getProfileUsernameFromPath()
      const initialSearchUsername = getUsernameFromUrl()
      if (initialProfileUsername) {
        loadProfile(initialProfileUsername, false)
      } else if (initialSearchUsername) {
        loadProfile(initialSearchUsername)
      }
    }

    function handlePopState() {
      const routeUsername = getProfileUsernameFromPath()
      if (routeUsername) {
        setPage('profile')
        loadProfile(routeUsername, false)
      } else {
        setPage('search')
        setProfile(null)
        setCandidate([])
        setError('')
      }
    }

    window.addEventListener('popstate', handlePopState)
    return () => window.removeEventListener('popstate', handlePopState)
  }, [])

  function handleSubmit(event) {
    event.preventDefault()
    loadProfile(username)
  }

  return (
    <main className="page-shell">
      <div className="app-window">
        <div className="window-titlebar">
          <span className="window-app-icon" aria-hidden="true">RA</span>
          <span className="window-title">RetroAchievements Player Viewer</span>
          <div className="window-controls" aria-hidden="true">
            <span className="window-minimize" /><span className="window-maximize" /><span className="window-close">x</span>
          </div>
        </div>
        <nav className="menu-bar" aria-label="Application menu">
          <span><u>F</u>ile</span><span><u>P</u>rofile</span><span><u>V</u>iew</span><span><u>H</u>elp</span>
          <span className="menu-caption">Achievement log / player stats</span>
        </nav>
        <div className="window-content">
      <header className="site-header">
        <a className="wordmark" href="/" aria-label="Player Progress home">
          <span className="wordmark-mark" aria-hidden="true">RA</span>
          <span>RETRO<br />PROGRESS</span>
        </a>
        <span className="header-note">Achievement log / player stats</span>
      </header>

      {page === 'search' && (
      <section className="hero" aria-labelledby="page-title">
        <div className="hero-heading">
          <span className="pixel-mark" aria-hidden="true">+</span>
          <div>
            <p className="eyebrow">RETROACHIEVEMENTS / PLAYER FILE</p>
            <h1 id="page-title">Achievement log</h1>
          </div>
        </div>

        <form className="search-form" onSubmit={handleSubmit}>
          <label className="visually-hidden" htmlFor="username">
            RetroAchievements username
          </label>
          <input
            id="username"
            name="username"
            type="search"
            maxLength={64}
            placeholder="Search a player"
            value={username}
            onChange={(event) => {
              setUsername(event.target.value)
              setCandidate([])
              setSearched(false)
              setError('')
            }}
            autoComplete="off"
            required
          />
          <button type="submit" disabled={loading}>
            {loading && loadingMode !== 'refresh' ? 'Searching...' : 'Search profile'}
          </button>
        </form>
      </section>
      )}

      {page === 'profile' && (
        <div className="profile-page-toolbar">
          <button className="back-to-search" type="button" onClick={returnToSearch}>
            <span className="back-arrow" aria-hidden="true" /> Search another player
          </button>
          <span className="eyebrow">PLAYER PROFILE</span>
        </div>
      )}

      {error && (page === 'search' || profile) && <p className="notice-error page-error" role="alert">{error}</p>}

      {page === 'profile' && loading && !profile && (
        <section className="opening-player-panel" aria-live="polite">
          <PlayerDetails
            player={playerDetails || { username }}
            label="PLAYER FILE"
          />
          <div className="opening-player-status">
            <span className="status-led" aria-hidden="true" />
            <span className="eyebrow">{loadingMode === 'refresh' ? 'COLLECTING PLAYER DATA' : 'READING SAVE FILE'}</span>
          </div>
          <h2>{loadingMode === 'refresh' ? 'Building your achievement log' : 'Opening player file'}</h2>
          <p>{loadingMode === 'refresh'
            ? 'Fetching the player’s game progress and point summaries, then saving a fresh snapshot.'
            : 'Loading the latest saved snapshot from the database.'}</p>
          <div className="indeterminate-track" role="progressbar" aria-label={loadingMode === 'refresh' ? 'Collecting player data' : 'Loading saved profile'}>
            <span />
          </div>
          <p className="opening-player-footnote">You can stay on this page while the file is prepared.</p>
        </section>
      )}

      {page === 'profile' && !loading && !profile && (error || playerDetails) && (
        <section className="profile-load-error">
          <PlayerDetails player={playerDetails || { username }} label="PLAYER FILE" />
          <p className="notice-error" role="alert">{error || 'The player file could not be opened.'}</p>
          <button
            className="choose-profile-button"
            type="button"
            onClick={() => refreshProfile(username, false, playerDetails)}
          >
            Try again
          </button>
        </section>
      )}

      {loading && page === 'search' && (
        <section className="notice-panel" aria-live="polite">
          <span className="notice-symbol" aria-hidden="true">...</span>
            <p>
              {loadingMode === 'lookup' ? 'Searching RetroAchievements players for: ' : loadingMode === 'refresh' ? 'Fetching and saving game progress for ' : 'Looking for saved profile data for '}
              <strong>{username}</strong>.
            </p>
        </section>
      )}

      {candidate.length > 0 && !profile && page === 'search' && (
        <section className="candidate-panel" aria-labelledby="candidate-title">
          <div className="candidate-panel-heading">
            <span className="eyebrow">CHOOSE A PLAYER</span>
            <span className="result-count">{candidate.length} MATCH{candidate.length === 1 ? '' : 'ES'}</span>
          </div>
          <div className="candidate-list">
            {candidate.map((match, index) => (
              <article className="candidate-card" key={`${match.username}-${index}`}>
                <Avatar player={match} className="candidate-avatar" />
                <div className="candidate-identity">
                  <p className="eyebrow">RETROACHIEVEMENTS ACCOUNT</p>
                  <h2 id={index === 0 ? 'candidate-title' : undefined}>{match.username}</h2>
                  <p className="candidate-motto">{match.motto || 'No motto set.'}</p>
                </div>
                <div className="candidate-points">
                  <strong>{formatPoints(match.total_points)}</strong>
                  <span>POINTS</span>
                </div>
                <button className="choose-profile-button" type="button" disabled={loading} onClick={() => refreshProfile(match.username, true, match)}>
                  {loading ? 'Loading...' : 'Open profile'}
                </button>
              </article>
            ))}
          </div>
          {searchNotice && <p className="candidate-note" role="status">{searchNotice}</p>}
          <p className="candidate-note">
            Searching only checks account details. Choose one player to collect and save their game progress.
          </p>
        </section>
      )}

      {!loading && searched && !error && page === 'search' && candidate.length === 0 && (
        <p className="candidate-note" role={searchNotice ? 'status' : undefined}>
          {searchNotice || `No player matches found for "${username}".`}
        </p>
      )}

      {profile && (
        <section className="results" aria-labelledby="results-title">
          <div className="profile-heading">
            <PlayerDetails
              player={profile.player_profile || playerDetails || { username: profile.username }}
              compact
              headingId="results-title"
              label="PLAYER SAVE FILE"
            />
            <div className="profile-actions">
              <div className="snapshot-meta">
                <span className="snapshot-dot" aria-hidden="true" />
                <span>Saved {formatCollectedAt(profile.collected_at)}</span>
              </div>
              {loading && <span className="refresh-status" role="status">Collecting fresh progress…</span>}
              <button
                className="profile-update-button"
                type="button"
                disabled={loading}
                onClick={() => refreshProfile(profile.username)}
              >
                {loading ? 'Updating...' : 'Update profile'}
              </button>
            </div>
          </div>

          <div className="section-heading">
            <div>
              <p className="eyebrow">{rankingDetails.eyebrow}</p>
              <h3>{rankingDetails.title}</h3>
            </div>
            <label className="ranking-picker">
              <span>Rank by</span>
              <select
                value={rankingMode}
                onChange={(event) => setRankingMode(event.target.value)}
              >
                {Object.entries(RANKING_MODES).map(([key, mode]) => (
                  <option key={key} value={key}>{mode.title}</option>
                ))}
              </select>
            </label>
          </div>
          <p className="ranking-description">{rankingDetails.description}</p>

          {activeRanking.length > 0 ? (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th scope="col" className="rank-column">#</th>
                    <th scope="col">GAME</th>
                    {rankingMode === 'closest_to_completion' ? (
                      <>
                        <th scope="col">COMPLETION</th>
                        <th scope="col" className="remaining-column">LEFT</th>
                      </>
                    ) : rankingMode === 'most_remaining_points' ? (
                      <th scope="col">POINTS LEFT</th>
                    ) : (
                      <>
                        <th scope="col">POINTS LEFT</th>
                        <th scope="col">POINTS EARNED</th>
                        <th scope="col">BALANCED SCORE</th>
                      </>
                    )}
                  </tr>
                </thead>
                <tbody>
                  {activeRanking.map((game, index) => (
                    <tr key={game.game_id}>
                      <td className="rank-cell">{String(index + 1).padStart(2, '0')}</td>
                      <td className="game-cell">{game.title}</td>
                      {rankingMode === 'closest_to_completion' ? (
                        <>
                          <td>
                            <div className="completion-cell">
                              <span className="completion-value">
                                {game.completion_percent.toFixed(1)}%
                              </span>
                              <span
                                className="progress-track"
                                role="progressbar"
                                aria-label={`${game.title} completion`}
                                aria-valuenow={game.completion_percent.toFixed(1)}
                                aria-valuemin="0"
                                aria-valuemax="100"
                              >
                                <span className="progress-fill" style={{ width: `${game.completion_percent}%` }} />
                              </span>
                              <span className="earned-count">
                                {game.num_awarded} / {game.num_awarded + game.remaining_achievements}
                              </span>
                            </div>
                          </td>
                          <td className="remaining-cell">
                            {game.remaining_achievements} <span>achievements</span>
                          </td>
                        </>
                      ) : rankingMode === 'most_remaining_points' ? (
                        <td className="remaining-cell">{formatPoints(game.remaining_points)}</td>
                      ) : (
                        <>
                          <td className="remaining-cell">{formatPoints(game.remaining_points)}</td>
                          <td className="remaining-cell">{game.point_progress_percent.toFixed(1)}%</td>
                          <td className="remaining-cell">{formatPoints(Math.round(game.balanced_opportunity_score))}</td>
                        </>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="empty-state">
              <h4>Nothing left unfinished in this snapshot.</h4>
              <p>No games with valid core-achievement counts need ranking.</p>
            </div>
          )}
          <p className="data-note">
            Showing saved data from collection run {profile.run_id}. Collect / update retrieves a fresh snapshot.
          </p>
        </section>
      )}

      <footer className="site-footer">
        <span>Built around your play history.</span>
        <span>DATA FROM RETROACHIEVEMENTS</span>
      </footer>
        </div>
      </div>
    </main>
  )
}

export default App
