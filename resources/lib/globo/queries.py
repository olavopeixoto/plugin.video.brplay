
EPG_BY_COORDINATES = """
query Epg($mediaId: ID!, $coordinates: CoordinatesData, $date: Date!) {
  broadcast(mediaId: $mediaId, coordinates: $coordinates) {
    mediaId
    imageOnAir(scale: X1080)
    channel {
      id
      name
      logo(format: PNG)
      slug
    }
    media {
      serviceId
      headline
      thumb(size: 720)
      availableFor
      title {
        slug
        headline
        titleId
      }
    }
    epgByDate(date: $date) {
      entries {
        titleId
        programId
        name
        metadata
        description
        startTime
        endTime
        durationInMinutes
        liveBroadcast
        tags
        contentRating
        title {
          titleId
          originProgramId
          releaseYear
          countries
          directorsNames
          castNames
          genresNames
          cover {
            landscape(scale: X1080)
            portrait
          }
          poster {
            web
          }
        }
      }
    }
  }
}
"""

EPG_BROADCAST_LIST = """
query getEpgBroadcastList($date: Date!, $affiliateCode: String) {
  broadcasts(filtersInput: {affiliateCode: $affiliateCode}) {
    mediaId
    imageOnAir(scale: X1080)
    transmissionId
    geofencing
    geoblocked
    media {
      serviceId
      liveThumbnail
      headline
      thumb(size: 720)
      availableFor
      title {
        slug
        headline
        titleId
      }
    }
    channel {
      id
      color
      name
      logo(format: PNG)
    }
    epgByDate(date: $date) {
      entries {
        name
        metadata
        description
        startTime
        endTime
        durationInMinutes
        liveBroadcast
        tags
        contentRating
        titleId
        title {
          titleId
          originProgramId
          releaseYear
          countries
          directorsNames
          castNames
          genresNames
          cover {
            landscape(scale: X1080)
            portrait
          }
          poster {
            web
          }
        }
      }
    }
  }
}
"""

CHANNELS_LIST = """
query getChannelsList($page: Int, $perPage: Int) {
  broadcastChannels(page: $page, perPage: $perPage, filtersInput: {filter: WITH_PAGES}) {
    page
    perPage
    hasNextPage
    nextPage
    resources {
      id
      pageIdentifier
      payTvServiceId
      name
      logo(format: PNG)
      trimmedLogo
      color
    }
  }
}
"""

CATEGORIES = """
query getCategories($page: Int, $perPage: Int) {
  categories(page: $page, perPage: $perPage) {
    hasNextPage
    nextPage
    resources {
      name
      background
      navigation {
        __typename
        ... on MenuSlugNavigation {
          slug
        }
        ... on MenuPageNavigation {
          identifier
        }
      }
    }
  }
}
"""

PAGE = """
query getPage($id: ID!, $type: PageType) {
  page(id: $id, filter: {type: $type}) {
    name
    identifier
    offerItems {
      __typename
      ... on PageOffer {
        title
        componentType
        offerId
      }
      ... on PageHighlight {
        headline
        callText
        componentType
        highlightId
      }
    }
  }
}
"""

OFFER = """
query getOffer($id: ID!, $page: Int, $perPage: Int) {
  genericOffer(id: $id) {
    __typename
    ... on Offer {
      id
      contentType
      paginatedItems(page: $page, perPage: $perPage) {
        hasNextPage
        nextPage
        resources {
          __typename
          ... on Title {
            titleId
            originVideoId
            headline
            description
            type
            releaseYear
            genresNames
            countries
            directorsNames
            castNames
            contentRating
            poster {
              web
            }
            cover {
              landscape(scale: X1080)
              web
            }
          }
          ... on Video {
            id
            headline
            description
            duration
            thumb
            availableFor
            serviceId
            title {
              titleId
              headline
            }
          }
          ... on Category {
            name
            background
            navigation {
              __typename
              ... on MenuSlugNavigation {
                slug
              }
              ... on MenuPageNavigation {
                identifier
              }
            }
          }
        }
      }
    }
    ... on RecommendedOffer {
      contentType
      items(page: $page, perPage: $perPage) {
        hasNextPage
        nextPage
        resources {
          __typename
          ... on Title {
            titleId
            originVideoId
            headline
            description
            type
            releaseYear
            genresNames
            countries
            directorsNames
            castNames
            contentRating
            poster {
              web
            }
            cover {
              landscape(scale: X1080)
              web
            }
          }
          ... on Video {
            id
            headline
            description
            duration
            thumb
            availableFor
            serviceId
            title {
              titleId
              headline
            }
          }
        }
      }
    }
  }
}
"""

TITLE_DETAILS = """
query getTitle($titleId: String, $page: Int, $perPage: Int) {
  title(titleId: $titleId) {
    titleId
    originVideoId
    headline
    description
    type
    releaseYear
    genresNames
    countries
    directorsNames
    castNames
    contentRating
    poster {
      web
    }
    cover {
      landscape(scale: X1080)
      web
    }
    structure {
      __typename
      ... on FilmPlaybackStructure {
        videoPlayback {
          id
          headline
          description
          duration
          thumb
          availableFor
          exhibitedAt
        }
      }
      ... on SeasonedStructure {
        seasons {
          resources {
            id
            number
            titleId
            totalEpisodes
            episodes(page: $page, perPage: $perPage) {
              hasNextPage
              nextPage
              resources {
                number
                seasonNumber
                seasonId
                video {
                  id
                  headline
                  description
                  duration
                  thumb
                  availableFor
                  exhibitedAt
                }
              }
            }
          }
        }
      }
      ... on EpisodeListStructure {
        episodes(page: $page, perPage: $perPage) {
          hasNextPage
          nextPage
          resources {
            id
            number
            seasonNumber
            video {
              id
              headline
              description
              duration
              thumb
              availableFor
              exhibitedAt
            }
          }
        }
        excerpts(page: $page, perPage: $perPage) {
          hasNextPage
          nextPage
          resources {
            id
            headline
            description
            duration
            thumb
            availableFor
            exhibitedAt
          }
        }
      }
    }
  }
}
"""

SEASON_EPISODES = """
query getSeasonEpisodes($titleId: String, $page: Int, $perPage: Int) {
  title(titleId: $titleId) {
    titleId
    headline
    poster {
      web
    }
    cover {
      landscape(scale: X1080)
      web
    }
    structure {
      __typename
      ... on SeasonedStructure {
        seasons {
          resources {
            id
            number
            episodes(page: $page, perPage: $perPage) {
              hasNextPage
              nextPage
              resources {
                number
                seasonNumber
                seasonId
                video {
                  id
                  headline
                  description
                  duration
                  thumb
                  availableFor
                  exhibitedAt
                }
              }
            }
          }
        }
      }
    }
  }
}
"""

SEARCH = """
query searchGloboplay($query: String!, $page: Int) {
  search {
    titles(query: $query, page: $page) {
      hasNextPage
      nextPage
      resources {
        titleId
        originVideoId
        headline
        description
        type
        releaseYear
        genresNames
        countries
        directorsNames
        castNames
        contentRating
        poster {
          web
        }
        cover {
          landscape(scale: X1080)
          web
        }
      }
    }
    videos(query: $query, page: $page) {
      hasNextPage
      nextPage
      resources {
        id
        headline
        description
        duration
        thumb
        availableFor
        serviceId
        title {
          titleId
          headline
        }
      }
    }
  }
}
"""
