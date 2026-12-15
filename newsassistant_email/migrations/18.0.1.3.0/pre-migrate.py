# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

"""Make the shared inbox alias a catch-all.

The alias record is loaded with ``noupdate="1"``, so an existing installation
keeps ``alias_contact = 'followers'``. With no parent record Odoo cannot resolve
that contact restriction (``_alias_get_error`` returns a configuration error)
and every inbound message is bounced, so the alias has to be switched to
``everyone``; ingestion is authorised in code instead (see
``models/news_snapshot_email.py``).
"""


def migrate(cr, version):
    cr.execute(
        """
        UPDATE mail_alias
           SET alias_contact = 'everyone'
          FROM ir_model_data AS d
         WHERE d.res_id = mail_alias.id
           AND d.model = 'mail.alias'
           AND d.module = 'newsassistant_email'
           AND d.name = 'mail_alias_news_snapshot'
           AND mail_alias.alias_contact <> 'everyone'
        """
    )
