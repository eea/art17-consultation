from datetime import datetime

from flask import (
    Blueprint,
    abort,
    flash,
    make_response,
    render_template,
    request,
    url_for,
    views,
)
from flask_principal import PermissionDenied
from sqlalchemy import func, or_
from werkzeug.datastructures import MultiDict
from werkzeug.utils import redirect

from art17.auth.security import current_user
from art17.common import (
    DATE_FORMAT,
    admin_perm,
    get_default_period,
    is_public_user,
    sta_cannot_change,
    assessor_cannot_change,
    commission_perm,
    sta_perm,
)
from art17.forms import CommentForm
from art17.mixins import HabitatMixin, SpeciesMixin
from art17.utils import sanitize_html
from art17.models import (
    Comment,
    Dataset,
    HabitatComment,
    RegisteredUser,
    Wiki,
    WikiChange,
    WikiComment,
    WikiTrail,
    WikiTrailChange,
    db,
    t_comments_read,
    t_habitat_comments_read,
    t_wiki_comments_read,
)
from instance.settings import EU_ASSESSMENT_MODE

comments = Blueprint("comments", __name__)


def mark_read(comment, user):
    comment.readers.append(user)


def mark_unread(comment, user):
    comment.readers.remove(user)


@comments.app_template_global("can_post_comment")
def can_post_comment(record):

    if EU_ASSESSMENT_MODE:
        return True
    if commission_perm.can():
        return False
    if not current_user.is_authenticated:
        return False
    if record.dataset and record.dataset.is_readonly:
        return False
    can_add = False
    if sta_cannot_change():
        can_add = False
    elif assessor_cannot_change():
        can_add = False
    elif sta_perm.can():
        if not record.user or record.user.has_role("stakeholder"):
            can_add = True
    else:
        can_add = True

    if can_add:
        authors = [c.author_id for c in record.comments]
        if current_user.id in authors:
            return False

    return not record.deleted and can_add


@comments.app_template_global("can_view_comments")
def can_view_comments(record):
    if EU_ASSESSMENT_MODE:
        return True
    if record.user and record.user.has_role("stakeholder"):
        return True
    if not current_user.is_authenticated:
        return False
    if is_public_user():
        return False
    if (
        sta_perm.can()
        and record.user
        and (record.user.has_role("assessor") or record.user.has_role("admin"))
    ):
        return False
    return True


@comments.app_template_global("can_edit_comment")
def can_edit_comment(comment):
    if not comment or (not current_user.is_authenticated and not EU_ASSESSMENT_MODE):
        return False
    if (
        comment
        and comment.record
        and comment.record.dataset
        and comment.record.dataset.is_readonly
    ):
        return False
    return (
        not comment.record.deleted
        and not comment.deleted
        and comment.author_id == current_user.id
        and not sta_cannot_change()
        and not assessor_cannot_change()
    )


@comments.app_template_global("can_toggle_read")
def can_toggle_read(comment):
    if not comment or not current_user.is_authenticated:
        return False

    if comment.author_id == current_user.id:
        return False

    return True


@comments.app_template_global("can_delete_comment")
def can_delete_comment(comment):
    if not comment or not current_user.is_authenticated:
        return False

    if comment.author_id == current_user.id:
        if sta_cannot_change() or assessor_cannot_change():
            return False
        return True

    return admin_perm.can()


class CommentsList(views.View):

    methods = ["GET", "POST"]

    def toggle_delete(self, comment):
        if not can_delete_comment(comment):
            raise PermissionDenied
        comment.deleted = not comment.deleted
        db.session.commit()

    def toggle_read(self, comment):
        if not can_toggle_read(comment):
            raise PermissionDenied
        if comment.read_for(current_user):
            mark_unread(comment, current_user)
        else:
            mark_read(comment, current_user)
        db.session.commit()

    def process_form(self, form, edited_comment):
        if form.validate():
            if edited_comment:
                if not can_edit_comment(edited_comment):
                    raise PermissionDenied
                edited_comment.comment = str(sanitize_html(form.comment.data))
                edited_comment.readers = []
                edited_comment.post_date = datetime.now().strftime(DATE_FORMAT)
            else:
                if not can_post_comment(self.record):
                    raise PermissionDenied
                if EU_ASSESSMENT_MODE:
                    user = RegisteredUser.query.filter_by(
                        id="test_for_eu_assessment"
                    ).first()
                    if not user:
                        user = RegisteredUser(
                            id="test_for_eu_assessment",
                            name="Test_for_eu_assessment",
                            account_date=datetime.now(),
                        )
                        db.session.add(user)
                        db.session.commit()
                    user_id = user.id
                else:
                    user_id = current_user.id
                comment = self.model_comment_cls(
                    subject=self.record.subject,
                    region=self.record.region,
                    user_id=self.record.user_id,
                    MS=self.record.MS,
                    comment=str(sanitize_html(form.comment.data)),
                    author_id=user_id,
                    post_date=datetime.now().strftime(DATE_FORMAT),
                    dataset_id=self.record.dataset_id,
                )
                db.session.add(comment)
            db.session.commit()
            if not edited_comment:
                if EU_ASSESSMENT_MODE:
                    mark_read(comment, user)
                else:
                    mark_read(comment, current_user)
                db.session.commit()
            return True
        else:
            flash("Please enter a valid comment.")

    def get_record_comment(self, comment_id):
        """A comment of the record in the URL (404 for any other comment)."""
        comment = db.session.get(self.model_comment_cls, comment_id)
        if comment is None or comment.record is not self.record:
            abort(404)
        return comment

    def process_action(self):
        """Mark as read/unread, delete/undelete, permanently delete (POST)."""
        if request.args.get("toggle"):
            self.toggle_read(self.get_record_comment(request.args["toggle"]))
        if request.args.get("delete"):
            comment = self.get_record_comment(request.args["delete"])
            if request.args.get("perm"):
                if not can_delete_comment(comment):
                    raise PermissionDenied
                db.session.delete(comment)
                db.session.commit()
            else:
                self.toggle_delete(comment)

    def dispatch_request(self, period, subject, region, user):
        try:
            int(period)
        except ValueError:
            abort(400)
        MS = request.args.get("MS")
        self.record = self.get_manual_record(period, subject, region, user, MS)
        if not self.record:
            abort(404)
        if not can_view_comments(self.record):
            raise PermissionDenied
        home_url = self.get_home_url(
            subject=subject, region=region, user=user, MS=MS, period=period
        )
        edited_comment = None
        if request.args.get("edit"):
            edited_comment = self.get_record_comment(request.args["edit"])
            if not can_edit_comment(edited_comment):
                raise PermissionDenied

        if request.method == "POST" and (
            request.args.get("toggle") or request.args.get("delete")
        ):
            self.process_action()
            return redirect(home_url)

        if request.method == "POST":
            form = CommentForm(request.form)
            if self.process_form(form, edited_comment):
                if edited_comment:
                    anchor = "comment-%s" % edited_comment.id
                else:
                    anchor = "theform"
                return redirect(
                    self.get_home_url(
                        subject=subject,
                        region=region,
                        user=user,
                        MS=MS,
                        period=period,
                        _anchor=anchor,
                    )
                )
        else:
            if edited_comment:
                form_data = MultiDict({"comment": edited_comment.comment})
            else:
                form_data = MultiDict({})
            form = CommentForm(form_data)

        html_content = render_template(
            "comments/list.html",
            record=self.record,
            form=form,
            edited_comment=edited_comment,
            home_url=home_url,
        )
        response = make_response(html_content)
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        return response


class SpeciesCommentsList(SpeciesMixin, CommentsList):
    def get_home_url(self, **kwargs):
        return url_for(".species-comments", **kwargs)


class HabitatCommentsList(HabitatMixin, CommentsList):
    def get_home_url(self, **kwargs):
        return url_for(".habitat-comments", **kwargs)


comments.add_url_rule(
    "/species/comments/<period>/<subject>/<region>/<user>/",
    view_func=SpeciesCommentsList.as_view("species-comments"),
)
comments.add_url_rule(
    "/habitat/comments/<period>/<subject>/<region>/<user>/",
    view_func=HabitatCommentsList.as_view("habitat-comments"),
)


class UserSummary(views.View):

    template = "history/history.html"

    def dispatch_request(self):
        from art17.summary.permissions import can_view_manual_assessment

        if not current_user.is_authenticated:
            raise PermissionDenied
        period = request.args.get("period") or get_default_period()
        period_obj = db.session.get(Dataset, period)
        if period_obj is None:
            abort(404)
        # the latest assessments, with the same visibility as the summary pages
        if not (admin_perm.can() or can_view_manual_assessment(period_obj)):
            raise PermissionDenied
        history = self.get_history(period)
        return render_template(
            self.template,
            history=history,
            subject_name=self.subject_name,
            summary_endpoint=self.summary_endpoint,
            period=period_obj,
        )

    def get_history(self, period):
        conclusions = (
            self.model_manual_cls.query.filter_by(dataset_id=period)
            .filter(
                or_(
                    self.model_manual_cls.deleted.is_(False),
                    self.model_manual_cls.deleted.is_(None),
                )
            )
            .order_by(self.model_manual_cls.last_update.desc())
            .limit(100)
        )
        comments_list = (
            self.model_comment_cls.query.filter_by(dataset_id=period)
            .filter(
                or_(
                    self.model_comment_cls.deleted.is_(False),
                    self.model_comment_cls.deleted.is_(None),
                )
            )
            .order_by(self.model_comment_cls.post_date.desc())
            .all()
        )

        wikis = {
            wiki_cls: wiki_cls.query.with_entities(wiki_cls.id).filter(
                getattr(wiki_cls, self.wiki_subject_column).isnot(None)
            )
            for wiki_cls in [Wiki, WikiTrail]
        }
        datasheets = (
            WikiChange.query.filter(
                WikiChange.dataset_id == period,
                WikiChange.active.is_(True),
                WikiChange.wiki_id.in_(wikis[Wiki]),
            )
            .order_by(WikiChange.changed.desc())
            .limit(100)
            .all()
        )
        audittrails = (
            WikiTrailChange.query.filter(
                WikiTrailChange.dataset_id == period,
                WikiTrailChange.active.is_(True),
                WikiTrailChange.wiki_id.in_(wikis[WikiTrail]),
            )
            .order_by(WikiTrailChange.changed.desc())
            .limit(100)
            .all()
        )
        ds_comments = (
            WikiComment.query.filter(
                WikiComment.dataset_id == period,
                or_(WikiComment.deleted.is_(False), WikiComment.deleted.is_(None)),
                WikiComment.wiki_id.in_(wikis[Wiki]),
            )
            .order_by(WikiComment.posted.desc())
            .limit(100)
            .all()
        )
        return {
            "conclusions": conclusions,
            "comments": comments_list,
            "datasheets": datasheets,
            "audittrails": audittrails,
            "datasheet_comments": ds_comments,
        }


class SpeciesUserSummary(SpeciesMixin, UserSummary):
    pass


class HabitatUserSummary(HabitatMixin, UserSummary):
    pass


comments.add_url_rule(
    "/history/species/", view_func=SpeciesUserSummary.as_view("species-history")
)
comments.add_url_rule(
    "/history/habitat/", view_func=HabitatUserSummary.as_view("habitat-history")
)


class _CommentCounterBase(object):
    def __init__(self, dataset_id, user_id):
        self.dataset_id = dataset_id
        self.user_id = user_id

    def _get_comments_query(self):
        return (
            db.session.query(
                self.subject_column,
                self.comment_cls.region,
                func.count("*"),
            )
            .filter(self.comment_cls.dataset_id == self.dataset_id)
            .filter(
                or_(
                    self.comment_cls.deleted.is_(False),
                    self.comment_cls.deleted.is_(None),
                )
            )
            .filter(self.comment_cls.author_id != self.user_id)
            .group_by(
                self.subject_column,
                self.comment_cls.region,
            )
        )

    def _get_comments_for_me_query(self):
        return (
            self._get_comments_query()
            .join(self.comment_cls.record)
            .filter_by(user_id=self.user_id)
        )

    def _get_wiki_comments_query(self):
        return (
            db.session.query(
                self.wiki_subject_column,
                Wiki.region_code,
                func.count(WikiComment.id),
            )
            .join(WikiComment.wiki)
            .filter(Wiki.dataset_id == self.dataset_id)
            .filter(
                or_(
                    WikiComment.deleted.is_(False),
                    WikiComment.deleted.is_(None),
                )
            )
            .filter(WikiComment.author_id != self.user_id)
            .filter(self.wiki_subject_column.is_(None))
            .group_by(
                self.wiki_subject_column,
                Wiki.region_code,
            )
        )

    def _count_unread(self, comments_query, read_table, reader_col):
        rv = {(row[0], row[1]): row[2] for row in comments_query}

        read_comments_query = comments_query.join(read_table).filter(
            getattr(read_table.c, reader_col) == self.user_id
        )
        for row in read_comments_query:
            count = row[2]
            rv[row[0], row[1]] -= count

        return rv

    def get_counts(self):
        return {
            "user": self._count_unread(
                self._get_comments_for_me_query(),
                self.read_table,
                "reader_user_id",
            ),
            "all": self._count_unread(
                self._get_comments_query(),
                self.read_table,
                "reader_user_id",
            ),
            "wiki": self._count_unread(
                self._get_wiki_comments_query(),
                t_wiki_comments_read,
                "reader_id",
            ),
        }

    def get_wiki_unread_count(self, subject, region):
        count_rv = self._count_unread(
            self._get_wiki_comments_query(),
            t_wiki_comments_read,
            "reader_id",
        )
        return count_rv.get((subject, region), 0)


class SpeciesCommentCounter(_CommentCounterBase):

    comment_cls = Comment
    subject_column = property(lambda self: Comment.assessment_speciesname)
    read_table = t_comments_read
    wiki_subject_column = property(lambda self: Wiki.assessment_speciesname)


class HabitatCommentCounter(_CommentCounterBase):

    comment_cls = HabitatComment
    subject_column = property(lambda self: HabitatComment.habitat)
    read_table = t_habitat_comments_read
    wiki_subject_column = property(lambda self: Wiki.habitatcode)
