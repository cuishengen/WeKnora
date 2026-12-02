package im

import (
	"context"
	"encoding/json"
	"testing"

	agenttools "github.com/Tencent/WeKnora/internal/agent/tools"
	"github.com/Tencent/WeKnora/internal/types"
	"github.com/stretchr/testify/require"
)

func TestScopedCompanyIMWebSearchRequiresExplicitQuickAgentProvider(t *testing.T) {
	for _, tc := range []struct {
		name     string
		mode     string
		enabled  bool
		provider string
		want     bool
	}{
		{name: "explicit quick search", mode: types.AgentModeQuickAnswer, enabled: true, provider: "chosen-provider", want: true},
		{name: "agent switch off", mode: types.AgentModeQuickAnswer, provider: "chosen-provider"},
		{name: "workspace default is insufficient", mode: types.AgentModeQuickAnswer, enabled: true},
		{name: "blank provider", mode: types.AgentModeQuickAnswer, enabled: true, provider: " \t"},
		{name: "smart tools remain disabled", mode: types.AgentModeSmartReasoning, enabled: true, provider: "chosen-provider"},
		{name: "unset mode remains disabled", enabled: true, provider: "chosen-provider"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			ctx := context.WithValue(context.Background(), companyIMContextKey{}, companyIMSubject{scopeKey: "scoped-channel"})
			ctx = types.WithTenantAPIKeyScope(ctx, types.TenantAPIKeyScope{
				KnowledgeBaseIDs: types.StringArray{"warehouse", "vendor"},
			})
			agent := &types.CustomAgent{Config: types.CustomAgentConfig{
				AgentMode: tc.mode, WebSearchEnabled: tc.enabled, WebSearchProviderID: tc.provider,
				KBSelectionMode: "all", KnowledgeBases: []string{"unrelated"},
				WebFetchEnabled: true, DataAnalysisEnabled: true,
				MCPSelectionMode: "all", MCPServices: []string{"private-mcp"},
				SkillsSelectionMode: "all", SelectedSkills: []string{"private-skill"},
				AccessLevel: types.AssistantAccessAutoWrite,
				AllowedTools: []string{agenttools.ToolSearchKnowledge, agenttools.ToolReadDocument, agenttools.ToolListDocuments,
					agenttools.ToolWebSearch, agenttools.ToolWebFetch, agenttools.ToolReadFile, agenttools.ToolShellExec, agenttools.ToolCallMCPTool},
			}}
			before, err := json.Marshal(agent)
			require.NoError(t, err)
			scoped := companyIMAgent(ctx, agent)
			require.Equal(t, tc.want, scoped.Config.WebSearchEnabled)
			require.Equal(t, tc.provider, scoped.Config.WebSearchProviderID)
			require.False(t, scoped.Config.WebFetchEnabled)
			require.False(t, scoped.Config.DataAnalysisEnabled)
			require.Equal(t, "selected", scoped.Config.KBSelectionMode)
			require.Equal(t, []string{"warehouse", "vendor"}, scoped.Config.KnowledgeBases)
			require.Equal(t, []string{agenttools.ToolSearchKnowledge, agenttools.ToolReadDocument, agenttools.ToolListDocuments}, scoped.Config.AllowedTools)
			require.Equal(t, "none", scoped.Config.MCPSelectionMode)
			require.Empty(t, scoped.Config.MCPServices)
			require.Equal(t, "none", scoped.Config.SkillsSelectionMode)
			require.Empty(t, scoped.Config.SelectedSkills)
			require.Equal(t, types.AssistantAccessReadOnly, scoped.Config.AccessLevel)
			require.Contains(t, scoped.Config.SystemPrompt, "不提供整份文件的预览、下载地址或附件")
			require.Contains(t, scoped.Config.SystemPrompt, "只有本轮用户明确索取原件附件")
			if tc.want {
				require.Contains(t, scoped.Config.SystemPrompt, "公开的外部问题")
			} else {
				require.NotContains(t, scoped.Config.SystemPrompt, "已开启的联网搜索")
			}
			req := buildIMQARequest(&types.Session{}, "公开问题", "answer", "question", scoped, scoped.Config.KnowledgeBases, nil)
			require.Equal(t, tc.want, req.WebSearchEnabled)
			after, err := json.Marshal(agent)
			require.NoError(t, err)
			require.Equal(t, string(before), string(after), "request scoping must not mutate the saved agent")
		})
	}
}
