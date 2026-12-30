from castle.cms.tiles.base import BaseTile
from castle.cms import cache
from plone.supermodel import model
from zope import schema
from zope.schema.vocabulary import SimpleVocabulary

import re
import logging
import requests  # noqa: E402

logger = logging.getLogger('castle.cms')

PLUGIN_URL = 'https://www.facebook.com/plugins/page.php'
CACHE_KEY = 'castle.cms.facebook.plugin-mode.%s'
CACHE_TIMEOUT = 60 * 60

HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) '
        'AppleWebKit/537.36 (KHTML, like Gecko) '
        'Chrome/120.0.0.0 Safari/537.36'
    )
}


def page_needs_show_posts(page_id):
    # pages can be directly tested here:
    # https://developers.facebook.com/documentation/plugins/page-plugin
    if not page_id:
        return False

    cache_key = CACHE_KEY % page_id

    try:
        cached = cache.get(cache_key)
        if cached in ('timeline', 'show_posts'):
            return cached == 'show_posts'
    except Exception:
        logger.debug('Facebook plugin cache lookup failed', exc_info=True)

    try:
        # request posts from facebook using default values from docs
        # 'timeline' format is standard, and looks newer
        response = requests.get(
            PLUGIN_URL,
            params={
                'href': 'https://www.facebook.com/%s' % page_id,
                'tabs': 'timeline',
                'width': '500',
                'height': '700',
                'locale': 'en_US',
            },
            headers=HEADERS,
            timeout=5,
        )
        response.raise_for_status()

        # legacy plugin contains "Follow Page" button
        html = response.text
        needs_show_posts = (
            'Follow Page' in html and 'userContent' not in html
        )

        # if facebook doesn't return a timeline, use deprecated show_posts
        cache.set(
            cache_key,
            'show_posts' if needs_show_posts else 'timeline',
            CACHE_TIMEOUT
        )

        return needs_show_posts

    except Exception:
        logger.warning(
            'Unable to detect Facebook plugin mode for %s',
            page_id,
            exc_info=True
        )
        return False


class FacebookPageTile(BaseTile):
    def render(self):
        content = self.data.get('href', '') or ''

        urlRegEx = r".*facebook\.com/([a-zA-Z0-9]+)/?"
        urlParser = re.compile(urlRegEx)
        matches = urlParser.match(content)

        if matches is None:
            return ''

        self.pageID = matches.group(1)

        self.parameters = {}
        validFields = IFacebookPageTileSchema._InterfaceClass__attrs.keys()

        # Prevent any additional values from being passed to FB
        for key in self.data.keys():
            if key in validFields:
                self.parameters[key] = self.data.get(key, '')

        timeline = self.parameters.get('timeline', '') or ''
        self.show_posts = False
        self.tabs_attr = timeline
        self.show_posts_attr = None
        if timeline == 'timeline' and page_needs_show_posts(self.pageID):
            # legacy Facebook Page plugins ignore timeline tabs and
            # only render posts when the deprecated show_posts flag is set
            self.show_posts = True
            self.tabs_attr = None
            self.show_posts_attr = 'true'

        return self.index()


class IFacebookPageTileSchema(model.Schema):
    href = schema.URI(
        title=u"URL",
        description=u"URL to the Facebook page to include in the tile."
    )

    hide_cover = schema.Bool(
        title=u"Hide cover photo",
        description=u"Don't include the page's cover photo in the tile."
    )

    show_facepile = schema.Bool(
        title=u"Show friend's faces",
        description=u"Show friends of the current user who liked the page."
    )

    small_header = schema.Bool(
        title=u"Use small header",
        description=u"Show a smaller, less detailed header."
    )

    timeline = schema.Choice(
        title=u"Show timeline",
        description=u"Show past posts by the Facebook page being embedded.",
        vocabulary=SimpleVocabulary.fromValues(['', 'timeline', 'events'])
    )
