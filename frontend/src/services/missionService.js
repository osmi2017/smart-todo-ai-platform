import { useCrudService } from '../utils/createCrudService';

export const useMissionService = () => {
  const service = useCrudService('/missions', {
    resourceName: 'missions',
    formatData: (data) => {
      const formatted = {
        title: data.title,
        description: data.description || '',
        destination_name: data.destination_name || '',
        destination_lat: data.destination_lat || null,
        destination_lng: data.destination_lng || null,
        distance_km: data.distance_km || null,
        start_date: data.start_date || null,
        end_date: data.end_date || null,
        cost_per_diem: data.cost_per_diem || 0,
        cost_accommodation: data.cost_accommodation || 0,
        cost_transport: data.cost_transport || 0,
        cost_other: data.cost_other || 0,
        currency: data.currency || 'xof',
        expense_report: data.expense_report || '',
        mission_report: data.mission_report || '',
        project: data.project || null,
        tasks: data.tasks || [],
        milestones: data.milestones || [],
      };
      if (data.member_ids !== undefined) formatted.member_ids = data.member_ids;
      if (data.leader_id !== undefined) formatted.leader_id = data.leader_id;
      return formatted;
    },
    extraActions: (axiosInstance) => {
      const postAction = (path) => async (id, data = {}) => {
        const response = await axiosInstance.post(`/missions/${id}/${path}/`, data);
        return response.data;
      };
      return {
        endMission: postAction('end_mission'),
        startMission: postAction('start_mission'),
        cancelMission: postAction('cancel_mission'),
        submitMission: postAction('submit'),
        approveMission: postAction('approve'),
        rejectMission: postAction('reject'),
        resubmitMission: postAction('resubmit'),
        startWorkflow: postAction('start'),
        submitReport: postAction('submit_report'),
        settleMission: postAction('settle'),
        justifyCap: postAction('justify_cap'),
        recordAdvance: postAction('record_advance'),
        justifyExpense: postAction('justify_expense'),
        updateCosts: async (id, data) => {
          const response = await axiosInstance.patch(`/missions/${id}/update_costs/`, data);
          return response.data;
        },
        updateReports: async (id, data) => {
          const response = await axiosInstance.patch(`/missions/${id}/update_reports/`, data);
          return response.data;
        },
        getMissionHistory: async (id) => {
          const response = await axiosInstance.get(`/missions/${id}/history/`);
          return response.data;
        },
        getAvailableActions: async (id) => {
          const response = await axiosInstance.get(`/missions/${id}/available-actions/`);
          return response.data;
        },
        getExpenses: async (missionId) => {
          const response = await axiosInstance.get('/mission-expenses/', {
            params: { mission: missionId },
          });
          return response.data;
        },
        createExpense: async (data) => {
          const response = await axiosInstance.post('/mission-expenses/', data);
          return response.data;
        },
        deleteExpense: async (expenseId) => {
          await axiosInstance.delete(`/mission-expenses/${expenseId}/`);
        },
      };
    },
  });

  return {
    getMissions: service.getAll,
    getMission: service.getOne,
    createMission: service.create,
    updateMission: service.update,
    deleteMission: service.remove,
    endMission: service.endMission,
    startMission: service.startMission,
    cancelMission: service.cancelMission,
    submitMission: service.submitMission,
    approveMission: service.approveMission,
    rejectMission: service.rejectMission,
    resubmitMission: service.resubmitMission,
    startWorkflow: service.startWorkflow,
    submitReport: service.submitReport,
    settleMission: service.settleMission,
    justifyCap: service.justifyCap,
    recordAdvance: service.recordAdvance,
    justifyExpense: service.justifyExpense,
    getMissionHistory: service.getMissionHistory,
    getAvailableActions: service.getAvailableActions,
    getExpenses: service.getExpenses,
    createExpense: service.createExpense,
    deleteExpense: service.deleteExpense,
    updateCosts: service.updateCosts,
    updateReports: service.updateReports,
  };
};
