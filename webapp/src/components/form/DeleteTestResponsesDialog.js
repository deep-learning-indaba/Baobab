import React from 'react';
import { useTranslation } from 'react-i18next';
import { ConfirmModal } from '../Modal';

const DeleteTestResponsesDialog = ({ visible, count, onOK, onCancel }) => {
  const { t } = useTranslation();
  return (
    <ConfirmModal
      visible={visible}
      onOK={onOK}
      onCancel={onCancel}
      okText={t('Delete')}
      cancelText={t('Cancel')}
      danger
    >
      <p className="font-semibold mb-2">{t('Delete {{count}} test responses?', { count })}</p>
      <p>{t("This also deletes reviews of these responses. This can't be undone.")}</p>
    </ConfirmModal>
  );
};

export default DeleteTestResponsesDialog;
