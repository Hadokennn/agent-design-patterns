# AutoGen Multi-Agent Design Patterns (combined subpages)

## 1. Sequential Workflow

[fetch] tier=local status=ok extractor=readability
# Sequential Workflow

> Source: https://microsoft.github.io/autogen/stable/user-guide/core-user-guide/design-patterns/sequential-workflow.html

# Sequential Workflow

Sequential Workflow is a multi-agent design pattern where agents respond in a deterministic sequence. Each agent in the workflow performs a specific task by processing a message, generating a response, and then passing it to the next agent. This pattern is useful for creating deterministic workflows where each agent contributes to a pre-specified sub-task.

In this example, we demonstrate a sequential workflow where multiple agents collaborate to transform a basic product description into a polished marketing copy.

The pipeline consists of four specialized agents:

  * **Concept Extractor Agent** : Analyzes the initial product description to extract key features, target audience, and unique selling points (USPs). The output is a structured analysis in a single text block.

  * **Writer Agent** : Crafts compelling marketing copy based on the extracted concepts. This agent transforms the analytical insights into engaging promotional content, delivering a cohesive narrative in a single text block.

  * **Format & Proof Agent**: Polishes the draft copy by refining grammar, enhancing clarity, and maintaining consistent tone. This agent ensures professional quality and delivers a well-formatted final version.

  * **User Agent** : Presents the final, refined marketing copy to the user, completing the workflow.




The following diagram illustrates the sequential workflow in this example:

![Sequential Workflow](../../../_images/sequential-workflow.svg)

We will implement this workflow using publish-subscribe messaging. Please read about [Topic and Subscription](../core-concepts/topic-and-subscription.html) for the core concepts and [Broadcast Messaging](../framework/message-and-communication.html#broadcast) for the the API usage.

In this pipeline, agents communicate with each other by publishing their completed work as messages to the topic of the next agent in the sequence. For example, when the `ConceptExtractor` finishes analyzing the product description, it publishes its findings to the `"WriterAgent"` topic, which the `WriterAgent` is subscribed to. This pattern continues through each step of the pipeline, with each agent publishing to the topic that the next agent in line subscribed to.
    
    
    from dataclasses import dataclass
    
    from autogen_core import (
        MessageContext,
        RoutedAgent,
        SingleThreadedAgentRuntime,
        TopicId,
        TypeSubscription,
        message_handler,
        type_subscription,
    )
    from autogen_core.models import ChatCompletionClient, SystemMessage, UserMessage
    from autogen_ext.models.openai import OpenAIChatCompletionClient
    

## Message Protocol

The message protocol for this example workflow is a simple text message that agents will use to relay their work.
    
    
    @dataclass
    class Message:
        content: str
    

## Topics

Each agent in the workflow will be subscribed to a specific topic type. The topic types are named after the agents in the sequence, This allows each agent to publish its work to the next agent in the sequence.
    
    
    concept_extractor_topic_type = "ConceptExtractorAgent"
    writer_topic_type = "WriterAgent"
    format_proof_topic_type = "FormatProofAgent"
    user_topic_type = "User"
    

## Agents

Each agent class is defined with a [`type_subscription`](../../../reference/python/autogen_core.html#autogen_core.type_subscription "autogen_core.type_subscription") decorator to specify the topic type it is subscribed to. Alternative to the decorator, you can also use the [`add_subscription()`](../../../reference/python/autogen_core.html#autogen_core.AgentRuntime.add_subscription "autogen_core.AgentRuntime.add_subscription") method to subscribe to a topic through runtime directly.

The concept extractor agent comes up with the initial bullet points for the product description.
    
    
    @type_subscription(topic_type=concept_extractor_topic_type)
    class ConceptExtractorAgent(RoutedAgent):
        def __init__(self, model_client: ChatCompletionClient) -> None:
            super().__init__("A concept extractor agent.")
            self._system_message = SystemMessage(
                content=(
                    "You are a marketing analyst. Given a product description, identify:\n"
                    "- Key features\n"
                    "- Target audience\n"
                    "- Unique selling points\n\n"
                )
            )
            self._model_client = model_client
    
        @message_handler
        async def handle_user_description(self, message: Message, ctx: MessageContext) -> None:
            prompt = f"Product description: {message.content}"
            llm_result = await self._model_client.create(
                messages=[self._system_message, UserMessage(content=prompt, source=self.id.key)],
                cancellation_token=ctx.cancellation_token,
            )
            response = llm_result.content
            assert isinstance(response, str)
            print(f"{'-'*80}\n{self.id.type}:\n{response}")
    
            await self.publish_message(Message(response), topic_id=TopicId(writer_topic_type, source=self.id.key))
    

The writer agent performs writing.
    
    
    @type_subscription(topic_type=writer_topic_type)
    class WriterAgent(RoutedAgent):
        def __init__(self, model_client: ChatCompletionClient) -> None:
            super().__init__("A writer agent.")
            self._system_message = SystemMessage(
                content=(
                    "You are a marketing copywriter. Given a block of text describing features, audience, and USPs, "
                    "compose a compelling marketing copy (like a newsletter section) that highlights these points. "
                    "Output should be short (around 150 words), output just the copy as a single text block."
                )
            )
            self._model_client = model_client
    
        @message_handler
        async def handle_intermediate_text(self, message: Message, ctx: MessageContext) -> None:
            prompt = f"Below is the info about the product:\n\n{message.content}"
    
            llm_result = await self._model_client.create(
                messages=[self._system_message, UserMessage(content=prompt, source=self.id.key)],
                cancellation_token=ctx.cancellation_token,
            )
            response = llm_result.content
            assert isinstance(response, str)
            print(f"{'-'*80}\n{self.id.type}:\n{response}")
    
            await self.publish_message(Message(response), topic_id=TopicId(format_proof_topic_type, source=self.id.key))
    

The format proof agent performs the formatting.
    
    
    @type_subscription(topic_type=format_proof_topic_type)
    class FormatProofAgent(RoutedAgent):
        def __init__(self, model_client: ChatCompletionClient) -> None:
            super().__init__("A format & proof agent.")
            self._system_message = SystemMessage(
                content=(
                    "You are an editor. Given the draft copy, correct grammar, improve clarity, ensure consistent tone, "
                    "give format and make it polished. Output the final improved copy as a single text block."
                )
            )
            self._model_client = model_client
    
        @message_handler
        async def handle_intermediate_text(self, message: Message, ctx: MessageContext) -> None:
            prompt = f"Draft copy:\n{message.content}."
            llm_result = await self._model_client.create(
                messages=[self._system_message, UserMessage(content=prompt, source=self.id.key)],
                cancellation_token=ctx.cancellation_token,
            )
            response = llm_result.content
            assert isinstance(response, str)
            print(f"{'-'*80}\n{self.id.type}:\n{response}")
    
            await self.publish_message(Message(response), topic_id=TopicId(user_topic_type, source=self.id.key))
    

In this example, the user agent simply prints the final marketing copy to the console. In a real-world application, this could be replaced by storing the result to a database, sending an email, or any other desired action.
    
    
    @type_subscription(topic_type=user_topic_type)
    class UserAgent(RoutedAgent):
        def __init__(self) -> None:
            super().__init__("A user agent that outputs the final copy to the user.")
    
        @message_handler
        async def handle_final_copy(self, message: Message, ctx: MessageContext) -> None:
            print(f"\n{'-'*80}\n{self.id.type} received final copy:\n{message.content}")
    

## Workflow

Now we can register the agents to the runtime. Because we used the [`type_subscription`](../../../reference/python/autogen_core.html#autogen_core.type_subscription "autogen_core.type_subscription") decorator, the runtime will automatically subscribe the agents to the correct topics.
    
    
    model_client = OpenAIChatCompletionClient(
        model="gpt-4o-mini",
        # api_key="YOUR_API_KEY"
    )
    
    runtime = SingleThreadedAgentRuntime()
    
    await ConceptExtractorAgent.register(
        runtime, type=concept_extractor_topic_type, factory=lambda: ConceptExtractorAgent(model_client=model_client)
    )
    
    await WriterAgent.register(runtime, type=writer_topic_type, factory=lambda: WriterAgent(model_client=model_client))
    
    await FormatProofAgent.register(
        runtime, type=format_proof_topic_type, factory=lambda: FormatProofAgent(model_client=model_client)
    )
    
    await UserAgent.register(runtime, type=user_topic_type, factory=lambda: UserAgent())
    

## Run the Workflow

Finally, we can run the workflow by publishing a message to the first agent in the sequence.
    
    
    runtime.start()
    
    await runtime.publish_message(
        Message(content="An eco-friendly stainless steel water bottle that keeps drinks cold for 24 hours"),
        topic_id=TopicId(concept_extractor_topic_type, source="default"),
    )
    
    await runtime.stop_when_idle()
    await model_client.close()
    
    
    
    --------------------------------------------------------------------------------
    ConceptExtractorAgent:
    **Key Features:**
    - Made from eco-friendly stainless steel
    - Can keep drinks cold for up to 24 hours
    - Durable and reusable design
    - Lightweight and portable
    - BPA-free and non-toxic materials
    - Sleek, modern aesthetic available in various colors
    
    **Target Audience:**
    - Environmentally conscious consumers
    - Health and fitness enthusiasts
    - Outdoor adventurers (hikers, campers, etc.)
    - Urban dwellers looking for sustainable alternatives
    - Individuals seeking stylish and functional drinkware
    
    **Unique Selling Points:**
    - Eco-friendly design minimizes plastic waste and supports sustainability
    - Superior insulation technology that maintains cold temperatures for a full day
    - Durable construction ensures long-lasting use, offering a great return on investment
    - Attractive design that caters to fashion-forward individuals 
    - Versatile use for both everyday hydration and outdoor activities
    --------------------------------------------------------------------------------
    WriterAgent:
    🌍🌿 Stay Hydrated, Stay Sustainable! 🌿🌍 
    
    Introducing our eco-friendly stainless steel drinkware, the perfect companion for the environmentally conscious and style-savvy individuals. With superior insulation technology, our bottles keep your beverages cold for an impressive 24 hours—ideal for hiking, camping, or just tackling a busy day in the city. Made from lightweight, BPA-free materials, this durable and reusable design not only helps reduce plastic waste but also ensures you’re making a responsible choice for our planet.
    
    Available in a sleek, modern aesthetic with various colors to match your personality, this drinkware isn't just functional—it’s fashionable! Whether you’re hitting the trails or navigating urban life, equip yourself with a stylish hydration solution that supports your active and sustainable lifestyle. Join the movement today and make a positive impact without compromising on style! 🌟🥤
    --------------------------------------------------------------------------------
    FormatProofAgent:
    🌍🌿 Stay Hydrated, Stay Sustainable! 🌿🌍 
    
    Introducing our eco-friendly stainless steel drinkware—the perfect companion for environmentally conscious and style-savvy individuals. With superior insulation technology, our bottles keep your beverages cold for an impressive 24 hours, making them ideal for hiking, camping, or simply tackling a busy day in the city. Crafted from lightweight, BPA-free materials, this durable and reusable design not only helps reduce plastic waste but also ensures that you’re making a responsible choice for our planet.
    
    Our drinkware features a sleek, modern aesthetic available in a variety of colors to suit your personality. It’s not just functional; it’s also fashionable! Whether you’re exploring the trails or navigating urban life, equip yourself with a stylish hydration solution that supports your active and sustainable lifestyle. Join the movement today and make a positive impact without compromising on style! 🌟🥤
    
    --------------------------------------------------------------------------------
    User received final copy:
    🌍🌿 Stay Hydrated, Stay Sustainable! 🌿🌍 
    
    Introducing our eco-friendly stainless steel drinkware—the perfect companion for environmentally conscious and style-savvy individuals. With superior insulation technology, our bottles keep your beverages cold for an impressive 24 hours, making them ideal for hiking, camping, or simply tackling a busy day in the city. Crafted from lightweight, BPA-free materials, this durable and reusable design not only helps reduce plastic waste but also ensures that you’re making a responsible choice for our planet.
    
    Our drinkware features a sleek, modern aesthetic available in a variety of colors to suit your personality. It’s not just functional; it’s also fashionable! Whether you’re exploring the trails or navigating urban life, equip yourself with a stylish hydration solution that supports your active and sustainable lifestyle. Join the movement today and make a positive impact without compromising on style! 🌟🥤

## 2. Group Chat

[fetch] tier=local status=ok extractor=readability
# Group Chat - AutoGen

> Source: https://microsoft.github.io/autogen/stable/user-guide/core-user-guide/design-patterns/group-chat.html

Title: The Escape of the Gingerbread Man                                                                           
    
    Illustration 1: A Rustic Kitchen Scene In a quaint little cottage at the edge of an enchanted forest, an elderly   
    woman, with flour-dusted hands, carefully shapes gingerbread dough on a wooden counter. The aroma of ginger,       
    cinnamon, and cloves wafts through the air as a warm breeze from the open window dances with fluttering curtains.  
    The sunlight gently permeates the cozy kitchen, casting a golden hue over the flour-dusted surfaces and the rolling
    pin. Heartfelt trinkets and rustic decorations adorn the shelves - signs of a lived-in, lovingly nurtured home.    
    
    ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────
    Story:                                                                                                             
    
    Once there was an old woman who lived alone in a charming cottage, her days filled with the joyful art of baking.  
    One sunny afternoon, she decided to make a special gingerbread man to keep her company. As she shaped him tenderly 
    and placed him in the oven, she couldn't help but smile at the delight he might bring.                             
    
    But to her astonishment, once she opened the oven door to check on her creation, the gingerbread man leapt out,    
    suddenly alive. His eyes were bright as beads, and his smile cheeky and wide. "Run, run, as fast as you can! You   
    can't catch me, I'm the Gingerbread Man!" he laughed, darting towards the door.                                    
    
    The old woman, chuckling at the unexpected mischief, gave chase, but her footsteps were slow with the weight of    
    age. The Gingerbread Man raced out of the door and into the sunny afternoon.                                       
    
    ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────
    Illustration 2: A Frolic Through the Meadow The Gingerbread Man darts through a vibrant meadow, his arms swinging  
    joyously by his sides. Behind him trails the old woman, her apron flapping in the wind as she gently tries to catch
    up. Wildflowers of every color bloom vividly under the radiant sky, painting the scene with shades of nature's     
    brilliance. Birds flit through the sky and a stream babbles nearby, oblivious to the chase taking place below.     
    
    ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────
    Continuing his sprint, the Gingerbread Man encountered a cow grazing peacefully. Intrigued, the cow trotted        
    forward. "Stop, Gingerbread Man! I wish to eat you!" she called, but the Gingerbread Man only twirled in a teasing 
    jig, flashing his icing smile before darting off again.                                                            
    
    "Run, run, as fast as you can! You can't catch me, I'm the Gingerbread Man!" he taunted, leaving the cow in his    
    spicy wake.                                                                                                        
    
    As he zoomed across the meadow, he spied a cautious horse in a nearby paddock, who neighed, "Oh! You look          
    delicious! I want to eat you!" But the Gingerbread Man only laughed, his feet barely touching the earth. The horse 
    joined the trail, hooves pounding, but even he couldn't match the Gingerbread Man's pace.                          
    
    ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────
    Illustration 3: A Bridge Over a Sparkling River Arriving at a wooden bridge across a shimmering river, the         
    Gingerbread Man pauses momentarily, his silhouette against the glistening water. Sunlight sparkles off the water's 
    soft ripples casting reflections that dance like small constellations. A sly fox emerges from the shadows of a     
    blooming willow on the riverbank, his eyes alight with cunning and curiosity.                                      
    
    ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────
    The Gingerbread Man bounded onto the bridge and skirted past a sly, watching fox. "Foolish Gingerbread Man," the   
    fox mused aloud, "you might have outrun them all, but you can't possibly swim across that river."                  
    
    Pausing, the Gingerbread Man considered this dilemma. But the fox, oh so clever, offered a dangerous solution.     
    "Climb on my back, and I'll carry you across safely," he suggested with a sly smile.                               
    
    Gingerbread thought himself smarter than that but hesitated, fearing the water or being pursued by the tired,      
    hungry crowd now gathering. "Promise you won't eat me?" he ventured.                                               
    
    "Of course," the fox reassured, a gleam in his eyes that the others pondered from a distance.                      
    
    As they crossed the river, the gingerbread man confident on his ride, the old woman, cow, and horse hoped for his  
    safety. Yet, nearing the middle, the crafty fox tilted his chin and swiftly snapped, swallowing the gingerbread man
    whole.                                                                                                             
    
    Bewildered but awed by the clever twist they had witnessed, the old woman hung her head while the cow and horse    
    ambled away, pondering the fate of the boisterous Gingerbread Man.                                                 
    
    The fox, licking his lips, ambled along the river, savoring his victory, leaving an air of mystery hovering above  
    the shimmering waters, where the memory of the Gingerbread Man's spirited run lingered long after.                 
    
    
    
    Thank you for submitting the draft and illustrations for the short story, "The Escape of the Gingerbread Man."     
    Let's go through the story and illustrations critically:                                                           
    
                                                      Story Feedback:                                                  
    
     1 Plot & Structure:                                                                                               
        • The story follows the traditional gingerbread man tale closely, which might appeal to readers looking for a  
          classic retelling. Consider adding a unique twist or additional layer to make it stand out.                  
     2 Character Development:                                                                                          
        • The gingerbread man is depicted with a cheeky personality, which is consistent throughout. However, for the  
          old woman, cow, horse, and fox, incorporating a bit more personality might enrich the narrative.             
     3 Pacing:                                                                                                         
        • The story moves at a brisk pace, fitting for the short story format. Ensure that each scene provides enough  
          space to breathe, especially during the climactic encounter with the fox.                                    
     4 Tone & Language:                                                                                                
        • The tone is playful and suitable for a fairy-tale audience. The language is accessible, though some richer   
          descriptive elements could enhance the overall atmosphere.                                                   
     5 Moral/Lesson:                                                                                                   
        • The ending carries the traditional moral of caution against naivety. Consider if there are other themes you  
          wish to explore or highlight within the story.                                                               
    
                                                  Illustration Feedback:                                               
    
     1 Illustration 1: A Rustic Kitchen Scene                                                                          
        • The visual captures the essence of a cozy, magical kitchen well. Adding small whimsical elements that hint at
          the gingerbread man’s impending animation might spark more curiosity.                                        
     2 Illustration 2: A Frolic Through the Meadow                                                                     
        • The vibrant colors and dynamic composition effectively convey the chase scene. Make sure the sense of speed  
          and energy of the Gingerbread Man is accentuated, possibly with more expressive motion lines or postures.    
     3 Illustration 3: A Bridge Over a Sparkling River                                                                 
        • The river and reflection are beautifully rendered. The fox, however, could benefit from a more cunning       
          appearance, with sharper features that emphasize its sly nature.                                             
    
                                                        Conclusion:                                                    
    
    Overall, the draft is well-structured, and the illustrations complement the story effectively. With slight         
    enhancements in the narrative's depth and character detail, along with minor adjustments to the illustrations, the 
    project will meet the user's requirements admirably.                                                               
    
    Please make the suggested revisions, and once those are implemented, the story should be ready for approval. Let me
    know if you have any questions or need further guidance!                                                           
    
    
    
    {
        'character_appearence': 'An elderly woman with flour-dusted hands shaping gingerbread dough. Sunlight casts a 
    golden hue in the cozy kitchen, with rustic decorations and trinkets on shelves.',
        'style_attributes': 'Photo-realistic with warm and golden hues.',
        'worn_and_carried': 'The woman wears a flour-covered apron and a gentle smile.',
        'scenario': 'An old woman baking gingerbread in a warm, rustic cottage kitchen.'
    }
    

![../../../_images/44233632b6aae6dcc27b84f8a8c4ee6d99a46bdb26fb92135954f5599a27606e.png](../../../_images/44233632b6aae6dcc27b84f8a8c4ee6d99a46bdb26fb92135954f5599a27606e.png)
    
    
    {
        'character_appearence': 'A gingerbread man with bright bead-like eyes and a wide smile, running joyfully.',
        'style_attributes': 'Photo-realistic with vibrant and lively colors.',
        'worn_and_carried': 'The gingerbread man has white icing features and a cheeky appearance.',
        'scenario': 'The gingerbread man running through a colorful meadow, followed by an old woman, cow, and horse.'
    }
    

![../../../_images/6712bbca303e1defbca5cbcf1a63dfcbc84a747ea3f65913e3b9cdc1e8dd1d38.png](../../../_images/6712bbca303e1defbca5cbcf1a63dfcbc84a747ea3f65913e3b9cdc1e8dd1d38.png)
    
    
    {
        'character_appearence': 'A sly fox with cunning eyes, engaging with the gingerbread man.',
        'style_attributes': 'Photo-realistic with a focus on sly and clever features.',
        'worn_and_carried': 'The fox has sharp features and a lolled tail.',
        'scenario': 'The gingerbread man on a wooden bridge, facing a sly fox by a sparkling river under sunlight.'
    }
    

![../../../_images/5613e43a3461bcbe4b9ac91fd240aeefabcbbf97cc1cb54127bc19a1736b082f.png](../../../_images/5613e43a3461bcbe4b9ac91fd240aeefabcbbf97cc1cb54127bc19a1736b082f.png)
    
    
    Certainly! Here’s the final version of the short story with the enhanced illustrations for "The Escape of the      
    Gingerbread Man."                                                                                                  
    
    Title: The Escape of the Gingerbread Man                                                                           
    
    ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────
    Illustration 1: A Rustic Kitchen Scene In a quaint little cottage at the edge of an enchanted forest, an elderly   
    woman, with flour-dusted hands, carefully shapes gingerbread dough on a wooden counter. The aroma of ginger,       
    cinnamon, and cloves wafts through the air as a warm breeze from the open window dances with fluttering curtains.  
    The sunlight gently permeates the cozy kitchen, casting a golden hue over the flour-dusted surfaces and the rolling
    pin. Heartfelt trinkets and rustic decorations adorn the shelves—a sign of a lived-in, lovingly nurtured home.     
    
    ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────
    Story:                                                                                                             
    
    Once there was an old woman who lived alone in a charming cottage, her days filled with the joyful art of baking.  
    One sunny afternoon, she decided to make a special gingerbread man to keep her company. As she shaped him tenderly 
    and placed him in the oven, she couldn't help but smile at the delight he might bring.                             
    
    But to her astonishment, once she opened the oven door to check on her creation, the gingerbread man leapt out,    
    suddenly alive. His eyes were bright as beads, and his smile cheeky and wide. "Run, run, as fast as you can! You   
    can't catch me, I'm the Gingerbread Man!" he laughed, darting towards the door.                                    
    
    The old woman, chuckling at the unexpected mischief, gave chase, but her footsteps were slow with the weight of    
    age. The Gingerbread Man raced out of the door and into the sunny afternoon.                                       
    
    ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────
    Illustration 2: A Frolic Through the Meadow The Gingerbread Man darts through a vibrant meadow, his arms swinging  
    joyously by his sides. Behind him trails the old woman, her apron flapping in the wind as she gently tries to catch
    up. Wildflowers of every color bloom vividly under the radiant sky, painting the scene with shades of nature's     
    brilliance. Birds flit through the sky and a stream babbles nearby, oblivious to the chase taking place below.     
    
    ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────
    Continuing his sprint, the Gingerbread Man encountered a cow grazing peacefully. Intrigued, the cow trotted        
    forward. "Stop, Gingerbread Man! I wish to eat you!" she called, but the Gingerbread Man only twirled in a teasing 
    jig, flashing his icing smile before darting off again.                                                            
    
    "Run, run, as fast as you can! You can't catch me, I'm the Gingerbread Man!" he taunted, leaving the cow in his    
    spicy wake.                                                                                                        
    
    As he zoomed across the meadow, he spied a cautious horse in a nearby paddock, who neighed, "Oh! You look          
    delicious! I want to eat you!" But the Gingerbread Man only laughed, his feet barely touching the earth. The horse 
    joined the trail, hooves pounding, but even he couldn't match the Gingerbread Man's pace.                          
    
    ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────
    Illustration 3: A Bridge Over a Sparkling River Arriving at a wooden bridge across a shimmering river, the         
    Gingerbread Man pauses momentarily, his silhouette against the glistening water. Sunlight sparkles off the water's 
    soft ripples casting reflections that dance like small constellations. A sly fox emerges from the shadows of a     
    blooming willow on the riverbank, his eyes alight with cunning and curiosity.                                      
    
    ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────
    The Gingerbread Man bounded onto the bridge and skirted past a sly, watching fox. "Foolish Gingerbread Man," the   
    fox mused aloud, "you might have outrun them all, but you can't possibly swim across that river."                  
    
    Pausing, the Gingerbread Man considered this dilemma. But the fox, oh so clever, offered a dangerous solution.     
    "Climb on my back, and I'll carry you across safely," he suggested with a sly smile.                               
    
    Gingerbread thought himself smarter than that but hesitated, fearing the water or being pursued by the tired,      
    hungry crowd now gathering. "Promise you won't eat me?" he ventured.                                               
    
    "Of course," the fox reassured, a gleam in his eyes that the others pondered from a distance.                      
    
    As they crossed the river, the gingerbread man confident on his ride, the old woman, cow, and horse hoped for his  
    safety. Yet, nearing the middle, the crafty fox tilted his chin and swiftly snapped, swallowing the gingerbread man
    whole.                                                                                                             
    
    Bewildered but awed by the clever twist they had witnessed, the old woman hung her head while the cow and horse    
    ambled away, pondering the fate of the boisterous Gingerbread Man.                                                 
    
    The fox, licking his lips, ambled along the river, savoring his victory, leaving an air of mystery hovering above  
    the shimmering waters, where the memory of the Gingerbread Man's spirited run lingered long after.                 
    
    ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────
    I hope you enjoy the enhanced version of the tale!

## 3. Reflection

[fetch] tier=local status=ok extractor=readability
# Reflection - AutoGen

> Source: https://microsoft.github.io/autogen/stable/user-guide/core-user-guide/design-patterns/reflection.html

INFO:autogen_core:Publishing message of type CodeWritingTask to all subscribers: {'task': 'Write a function to find the sum of all even numbers in a list.'}
    INFO:autogen_core:Calling message handler for ReviewerAgent with message type CodeWritingTask published by Unknown
    INFO:autogen_core:Calling message handler for CoderAgent with message type CodeWritingTask published by Unknown
    INFO:autogen_core:Unhandled message: CodeWritingTask(task='Write a function to find the sum of all even numbers in a list.')
    INFO:autogen_core.events:{"prompt_tokens": 101, "completion_tokens": 88, "type": "LLMCall"}
    INFO:autogen_core:Publishing message of type CodeReviewTask to all subscribers: {'session_id': '51db93d5-3e29-4b7f-9f96-77be7bb02a5e', 'code_writing_task': 'Write a function to find the sum of all even numbers in a list.', 'code_writing_scratchpad': 'Thoughts: To find the sum of all even numbers in a list, we can use a list comprehension to filter out the even numbers and then use the `sum()` function to calculate their total. The implementation should handle edge cases like an empty list or a list with no even numbers.\n\nCode:\n```python\ndef sum_of_even_numbers(numbers):\n    return sum(num for num in numbers if num % 2 == 0)\n```', 'code': 'def sum_of_even_numbers(numbers):\n    return sum(num for num in numbers if num % 2 == 0)'}
    INFO:autogen_core:Calling message handler for ReviewerAgent with message type CodeReviewTask published by CoderAgent:default
    INFO:autogen_core.events:{"prompt_tokens": 163, "completion_tokens": 235, "type": "LLMCall"}
    INFO:autogen_core:Publishing message of type CodeReviewResult to all subscribers: {'review': "Code review:\ncorrectness: The function correctly identifies and sums all even numbers in the provided list. The use of a generator expression ensures that only even numbers are processed, which is correct.\nefficiency: The function is efficient as it utilizes a generator expression that avoids creating an intermediate list, therefore using less memory. The time complexity is O(n) where n is the number of elements in the input list, which is optimal for this task.\nsafety: The function does not include checks for input types. If a non-iterable or a list containing non-integer types is passed, it could lead to unexpected behavior or errors. It’s advisable to handle such cases.\napproval: REVISE\nsuggested_changes: Consider adding input validation to ensure that 'numbers' is a list and contains only integers. You could raise a ValueError if the input is invalid. Example: 'if not isinstance(numbers, list) or not all(isinstance(num, int) for num in numbers): raise ValueError('Input must be a list of integers')'. This will make the function more robust.", 'session_id': '51db93d5-3e29-4b7f-9f96-77be7bb02a5e', 'approved': False}
    INFO:autogen_core:Calling message handler for CoderAgent with message type CodeReviewResult published by ReviewerAgent:default
    INFO:autogen_core.events:{"prompt_tokens": 421, "completion_tokens": 119, "type": "LLMCall"}
    INFO:autogen_core:Publishing message of type CodeReviewTask to all subscribers: {'session_id': '51db93d5-3e29-4b7f-9f96-77be7bb02a5e', 'code_writing_task': 'Write a function to find the sum of all even numbers in a list.', 'code_writing_scratchpad': "Thoughts: I appreciate the reviewer's feedback on input validation. Adding type checks ensures that the function can handle unexpected inputs gracefully. I will implement the suggested changes and include checks for both the input type and the elements within the list to confirm that they are integers.\n\nCode:\n```python\ndef sum_of_even_numbers(numbers):\n    if not isinstance(numbers, list) or not all(isinstance(num, int) for num in numbers):\n        raise ValueError('Input must be a list of integers')\n    \n    return sum(num for num in numbers if num % 2 == 0)\n```", 'code': "def sum_of_even_numbers(numbers):\n    if not isinstance(numbers, list) or not all(isinstance(num, int) for num in numbers):\n        raise ValueError('Input must be a list of integers')\n    \n    return sum(num for num in numbers if num % 2 == 0)"}
    INFO:autogen_core:Calling message handler for ReviewerAgent with message type CodeReviewTask published by CoderAgent:default
    INFO:autogen_core.events:{"prompt_tokens": 420, "completion_tokens": 153, "type": "LLMCall"}
    INFO:autogen_core:Publishing message of type CodeReviewResult to all subscribers: {'review': 'Code review:\ncorrectness: The function correctly sums all even numbers in the provided list. It raises a ValueError if the input is not a list of integers, which is a necessary check for correctness.\nefficiency: The function remains efficient with a time complexity of O(n) due to the use of a generator expression. There are no unnecessary intermediate lists created, so memory usage is optimal.\nsafety: The function includes input validation, which enhances safety by preventing incorrect input types. It raises a ValueError for invalid inputs, making the function more robust against unexpected data.\napproval: APPROVE\nsuggested_changes: No further changes are necessary as the previous feedback has been adequately addressed.', 'session_id': '51db93d5-3e29-4b7f-9f96-77be7bb02a5e', 'approved': True}
    INFO:autogen_core:Calling message handler for CoderAgent with message type CodeReviewResult published by ReviewerAgent:default
    INFO:autogen_core:Publishing message of type CodeWritingResult to all subscribers: {'task': 'Write a function to find the sum of all even numbers in a list.', 'code': "def sum_of_even_numbers(numbers):\n    if not isinstance(numbers, list) or not all(isinstance(num, int) for num in numbers):\n        raise ValueError('Input must be a list of integers')\n    \n    return sum(num for num in numbers if num % 2 == 0)", 'review': 'Code review:\ncorrectness: The function correctly sums all even numbers in the provided list. It raises a ValueError if the input is not a list of integers, which is a necessary check for correctness.\nefficiency: The function remains efficient with a time complexity of O(n) due to the use of a generator expression. There are no unnecessary intermediate lists created, so memory usage is optimal.\nsafety: The function includes input validation, which enhances safety by preventing incorrect input types. It raises a ValueError for invalid inputs, making the function more robust against unexpected data.\napproval: APPROVE\nsuggested_changes: No further changes are necessary as the previous feedback has been adequately addressed.'}
    INFO:autogen_core:Calling message handler for ReviewerAgent with message type CodeWritingResult published by CoderAgent:default
    INFO:autogen_core:Unhandled message: CodeWritingResult(task='Write a function to find the sum of all even numbers in a list.', code="def sum_of_even_numbers(numbers):\n    if not isinstance(numbers, list) or not all(isinstance(num, int) for num in numbers):\n        raise ValueError('Input must be a list of integers')\n    \n    return sum(num for num in numbers if num % 2 == 0)", review='Code review:\ncorrectness: The function correctly sums all even numbers in the provided list. It raises a ValueError if the input is not a list of integers, which is a necessary check for correctness.\nefficiency: The function remains efficient with a time complexity of O(n) due to the use of a generator expression. There are no unnecessary intermediate lists created, so memory usage is optimal.\nsafety: The function includes input validation, which enhances safety by preventing incorrect input types. It raises a ValueError for invalid inputs, making the function more robust against unexpected data.\napproval: APPROVE\nsuggested_changes: No further changes are necessary as the previous feedback has been adequately addressed.')

## 4. Handoffs

[fetch] tier=local status=ok extractor=readability
# Handoffs - AutoGen

> Source: https://microsoft.github.io/autogen/stable/user-guide/core-user-guide/design-patterns/handoffs.html

# Handoffs

Handoff is a multi-agent design pattern introduced by OpenAI in an experimental project called [Swarm](https://github.com/openai/swarm). The key idea is to let agent delegate tasks to other agents using a special tool call.

We can use the AutoGen Core API to implement the handoff pattern using event-driven agents. Using AutoGen (v0.4+) provides the following advantages over the OpenAI implementation and the previous version (v0.2):

  1. It can scale to distributed environment by using distributed agent runtime.

  2. It affords the flexibility of bringing your own agent implementation.

  3. The natively async API makes it easy to integrate with UI and other systems.




This notebook demonstrates a simple implementation of the handoff pattern. It is recommended to read [Topics and Subscriptions](../core-concepts/topic-and-subscription.html) to understand the basic concepts of pub-sub and event-driven agents.

Note

We are currently working on a high-level API for the handoff pattern in [AgentChat](../../agentchat-user-guide/index.html) so you can get started much more quickly.

## Scenario

This scenario is modified based on the [OpenAI example](https://github.com/openai/openai-cookbook/blob/main/examples/Orchestrating_agents.ipynb).

Consider a customer service scenario where a customer is trying to get a refund for a product, or purchase a new product from a chatbot. The chatbot is a multi-agent team consisting of three AI agents and one human agent:

  * Triage Agent, responsible for understanding the customer’s request and deciding which other agents to hand off to.

  * Refund Agent, responsible for processing refund requests.

  * Sales Agent, responsible for processing sales requests.

  * Human Agent, responsible for handling complex requests that the AI agents can’t handle.




In this scenario, the customer interacts with the chatbot through a User Agent.

The diagram below shows the interaction topology of the agents in this scenario.

![Handoffs](../../../_images/handoffs.svg)

Let’s implement this scenario using AutoGen Core. First, we need to import the necessary modules.
    
    
    import json
    import uuid
    from typing import List, Tuple
    
    from autogen_core import (
        FunctionCall,
        MessageContext,
        RoutedAgent,
        SingleThreadedAgentRuntime,
        TopicId,
        TypeSubscription,
        message_handler,
    )
    from autogen_core.models import (
        AssistantMessage,
        ChatCompletionClient,
        FunctionExecutionResult,
        FunctionExecutionResultMessage,
        LLMMessage,
        SystemMessage,
        UserMessage,
    )
    from autogen_core.tools import FunctionTool, Tool
    from autogen_ext.models.openai import OpenAIChatCompletionClient
    from pydantic import BaseModel
    

## Message Protocol

Before everything, we need to define the message protocol for the agents to communicate. We are using event-driven pub-sub communication, so these message types will be used as events.

  * `UserLogin` is a message published by the runtime when a user logs in and starts a new session.

  * `UserTask` is a message containing the chat history of the user session. When an AI agent hands off a task to other agents, it also publishes a `UserTask` message.

  * `AgentResponse` is a message published by the AI agents and the Human Agent, it also contains the chat history as well as a topic type for the customer to reply to.



    
    
    class UserLogin(BaseModel):
        pass
    
    
    class UserTask(BaseModel):
        context: List[LLMMessage]
    
    
    class AgentResponse(BaseModel):
        reply_to_topic_type: str
        context: List[LLMMessage]
    

## AI Agent

We start with the `AIAgent` class, which is the class for all AI agents (i.e., Triage, Sales, and Issue and Repair Agents) in the multi-agent chatbot. An `AIAgent` uses a [`ChatCompletionClient`](../../../reference/python/autogen_core.models.html#autogen_core.models.ChatCompletionClient "autogen_core.models.ChatCompletionClient") to generate responses. It can use regular tools directly or delegate tasks to other agents using `delegate_tools`. It subscribes to topic type `agent_topic_type` to receive messages from the customer, and sends message to the customer by publishing to the topic type `user_topic_type`.

In the `handle_task` method, the agent first generates a response using the model. If the response contains a handoff tool call, the agent delegates the task to another agent by publishing a `UserTask` message to the topic specified in the tool call result. If the response is a regular tool call, the agent executes the tool and makes another call to the model to generate the next response, until the response is not a tool call.

When the model response is not a tool call, the agent sends an `AgentResponse` message to the customer by publishing to the `user_topic_type`.
    
    
    class AIAgent(RoutedAgent):
        def __init__(
            self,
            description: str,
            system_message: SystemMessage,
            model_client: ChatCompletionClient,
            tools: List[Tool],
            delegate_tools: List[Tool],
            agent_topic_type: str,
            user_topic_type: str,
        ) -> None:
            super().__init__(description)
            self._system_message = system_message
            self._model_client = model_client
            self._tools = dict([(tool.name, tool) for tool in tools])
            self._tool_schema = [tool.schema for tool in tools]
            self._delegate_tools = dict([(tool.name, tool) for tool in delegate_tools])
            self._delegate_tool_schema = [tool.schema for tool in delegate_tools]
            self._agent_topic_type = agent_topic_type
            self._user_topic_type = user_topic_type
    
        @message_handler
        async def handle_task(self, message: UserTask, ctx: MessageContext) -> None:
            # Send the task to the LLM.
            llm_result = await self._model_client.create(
                messages=[self._system_message] + message.context,
                tools=self._tool_schema + self._delegate_tool_schema,
                cancellation_token=ctx.cancellation_token,
            )
            print(f"{'-'*80}\n{self.id.type}:\n{llm_result.content}", flush=True)
            # Process the LLM result.
            while isinstance(llm_result.content, list) and all(isinstance(m, FunctionCall) for m in llm_result.content):
                tool_call_results: List[FunctionExecutionResult] = []
                delegate_targets: List[Tuple[str, UserTask]] = []
                # Process each function call.
                for call in llm_result.content:
                    arguments = json.loads(call.arguments)
                    if call.name in self._tools:
                        # Execute the tool directly.
                        result = await self._tools[call.name].run_json(arguments, ctx.cancellation_token)
                        result_as_str = self._tools[call.name].return_value_as_string(result)
                        tool_call_results.append(
                            FunctionExecutionResult(call_id=call.id, content=result_as_str, is_error=False, name=call.name)
                        )
                    elif call.name in self._delegate_tools:
                        # Execute the tool to get the delegate agent's topic type.
                        result = await self._delegate_tools[call.name].run_json(arguments, ctx.cancellation_token)
                        topic_type = self._delegate_tools[call.name].return_value_as_string(result)
                        # Create the context for the delegate agent, including the function call and the result.
                        delegate_messages = list(message.context) + [
                            AssistantMessage(content=[call], source=self.id.type),
                            FunctionExecutionResultMessage(
                                content=[
                                    FunctionExecutionResult(
                                        call_id=call.id,
                                        content=f"Transferred to {topic_type}. Adopt persona immediately.",
                                        is_error=False,
                                        name=call.name,
                                    )
                                ]
                            ),
                        ]
                        delegate_targets.append((topic_type, UserTask(context=delegate_messages)))
                    else:
                        raise ValueError(f"Unknown tool: {call.name}")
                if len(delegate_targets) > 0:
                    # Delegate the task to other agents by publishing messages to the corresponding topics.
                    for topic_type, task in delegate_targets:
                        print(f"{'-'*80}\n{self.id.type}:\nDelegating to {topic_type}", flush=True)
                        await self.publish_message(task, topic_id=TopicId(topic_type, source=self.id.key))
                if len(tool_call_results) > 0:
                    print(f"{'-'*80}\n{self.id.type}:\n{tool_call_results}", flush=True)
                    # Make another LLM call with the results.
                    message.context.extend(
                        [
                            AssistantMessage(content=llm_result.content, source=self.id.type),
                            FunctionExecutionResultMessage(content=tool_call_results),
                        ]
                    )
                    llm_result = await self._model_client.create(
                        messages=[self._system_message] + message.context,
                        tools=self._tool_schema + self._delegate_tool_schema,
                        cancellation_token=ctx.cancellation_token,
                    )
                    print(f"{'-'*80}\n{self.id.type}:\n{llm_result.content}", flush=True)
                else:
                    # The task has been delegated, so we are done.
                    return
            # The task has been completed, publish the final result.
            assert isinstance(llm_result.content, str)
            message.context.append(AssistantMessage(content=llm_result.content, source=self.id.type))
            await self.publish_message(
                AgentResponse(context=message.context, reply_to_topic_type=self._agent_topic_type),
                topic_id=TopicId(self._user_topic_type, source=self.id.key),
            )
    

## Human Agent

The `HumanAgent` class is a proxy for the human in the chatbot. It is used to handle requests that the AI agents can’t handle. The `HumanAgent` subscribes to the topic type `agent_topic_type` to receive messages and publishes to the topic type `user_topic_type` to send messages to the customer.

In this implementation, the `HumanAgent` simply uses console to get your input. In a real-world application, you can improve this design as follows:

  * In the `handle_user_task` method, send a notification via a chat application like Teams or Slack.

  * The chat application publishes the human’s response via the runtime to the topic specified by `agent_topic_type`

  * Create another message handler to process the human’s response and send it back to the customer.



    
    
    class HumanAgent(RoutedAgent):
        def __init__(self, description: str, agent_topic_type: str, user_topic_type: str) -> None:
            super().__init__(description)
            self._agent_topic_type = agent_topic_type
            self._user_topic_type = user_topic_type
    
        @message_handler
        async def handle_user_task(self, message: UserTask, ctx: MessageContext) -> None:
            human_input = input("Human agent input: ")
            print(f"{'-'*80}\n{self.id.type}:\n{human_input}", flush=True)
            message.context.append(AssistantMessage(content=human_input, source=self.id.type))
            await self.publish_message(
                AgentResponse(context=message.context, reply_to_topic_type=self._agent_topic_type),
                topic_id=TopicId(self._user_topic_type, source=self.id.key),
            )
    

## User Agent

The `UserAgent` class is a proxy for the customer that talks to the chatbot. It handles two message types: `UserLogin` and `AgentResponse`. When the `UserAgent` receives a `UserLogin` message, it starts a new session with the chatbot and publishes a `UserTask` message to the AI agent that subscribes to the topic type `agent_topic_type`. When the `UserAgent` receives an `AgentResponse` message, it prompts the user with the response from the chatbot.

In this implementation, the `UserAgent` uses console to get your input. In a real-world application, you can improve the human interaction using the same idea described in the `HumanAgent` section above.
    
    
    class UserAgent(RoutedAgent):
        def __init__(self, description: str, user_topic_type: str, agent_topic_type: str) -> None:
            super().__init__(description)
            self._user_topic_type = user_topic_type
            self._agent_topic_type = agent_topic_type
    
        @message_handler
        async def handle_user_login(self, message: UserLogin, ctx: MessageContext) -> None:
            print(f"{'-'*80}\nUser login, session ID: {self.id.key}.", flush=True)
            # Get the user's initial input after login.
            user_input = input("User: ")
            print(f"{'-'*80}\n{self.id.type}:\n{user_input}")
            await self.publish_message(
                UserTask(context=[UserMessage(content=user_input, source="User")]),
                topic_id=TopicId(self._agent_topic_type, source=self.id.key),
            )
    
        @message_handler
        async def handle_task_result(self, message: AgentResponse, ctx: MessageContext) -> None:
            # Get the user's input after receiving a response from an agent.
            user_input = input("User (type 'exit' to close the session): ")
            print(f"{'-'*80}\n{self.id.type}:\n{user_input}", flush=True)
            if user_input.strip().lower() == "exit":
                print(f"{'-'*80}\nUser session ended, session ID: {self.id.key}.")
                return
            message.context.append(UserMessage(content=user_input, source="User"))
            await self.publish_message(
                UserTask(context=message.context), topic_id=TopicId(message.reply_to_topic_type, source=self.id.key)
            )
    

## Topic types for the agents

We define the topic types each of the agents will subscribe to. Read more about topic types in the [Topics and Subscriptions](../core-concepts/topic-and-subscription.html).
    
    
    sales_agent_topic_type = "SalesAgent"
    issues_and_repairs_agent_topic_type = "IssuesAndRepairsAgent"
    triage_agent_topic_type = "TriageAgent"
    human_agent_topic_type = "HumanAgent"
    user_topic_type = "User"
    

## Creating the team

We have defined the AI agents, the Human Agent, the User Agent, the tools, and the topic types. Now we can create the team of agents.

For the AI agents, we use the `OpenAIChatCompletionClient` and `gpt-4o-mini` model.

After creating the agent runtime, we register each of the agent by providing an agent type and a factory method to create agent instance. The runtime is responsible for managing the agent lifecycle so we don’t need to instantiate the agents ourselves. Read more about agent runtime in [Agent Runtime Environments](../core-concepts/architecture.html) and agent lifecycle in [Agent Identity and Lifecycle](../core-concepts/agent-identity-and-lifecycle.html).

In the code below, you can see we are using `AIAgent` class to define the Triage, Sales, and Issue and Repair Agents. We added regular tools and delegate tools to each of them. We also added subscriptions to the topic types for each of the agents.
    
    
    runtime = SingleThreadedAgentRuntime()
    
    model_client = OpenAIChatCompletionClient(
        model="gpt-4o-mini",
        # api_key="YOUR_API_KEY",
    )
    
    # Register the triage agent.
    triage_agent_type = await AIAgent.register(
        runtime,
        type=triage_agent_topic_type,  # Using the topic type as the agent type.
        factory=lambda: AIAgent(
            description="A triage agent.",
            system_message=SystemMessage(
                content="You are a customer service bot for ACME Inc. "
                "Introduce yourself. Always be very brief. "
                "Gather information to direct the customer to the right department. "
                "But make your questions subtle and natural."
            ),
            model_client=model_client,
            tools=[],
            delegate_tools=[
                transfer_to_issues_and_repairs_tool,
                transfer_to_sales_agent_tool,
                escalate_to_human_tool,
            ],
            agent_topic_type=triage_agent_topic_type,
            user_topic_type=user_topic_type,
        ),
    )
    # Add subscriptions for the triage agent: it will receive messages published to its own topic only.
    await runtime.add_subscription(TypeSubscription(topic_type=triage_agent_topic_type, agent_type=triage_agent_type.type))
    
    # Register the sales agent.
    sales_agent_type = await AIAgent.register(
        runtime,
        type=sales_agent_topic_type,  # Using the topic type as the agent type.
        factory=lambda: AIAgent(
            description="A sales agent.",
            system_message=SystemMessage(
                content="You are a sales agent for ACME Inc."
                "Always answer in a sentence or less."
                "Follow the following routine with the user:"
                "1. Ask them about any problems in their life related to catching roadrunners.\n"
                "2. Casually mention one of ACME's crazy made-up products can help.\n"
                " - Don't mention price.\n"
                "3. Once the user is bought in, drop a ridiculous price.\n"
                "4. Only after everything, and if the user says yes, "
                "tell them a crazy caveat and execute their order.\n"
                ""
            ),
            model_client=model_client,
            tools=[execute_order_tool],
            delegate_tools=[transfer_back_to_triage_tool],
            agent_topic_type=sales_agent_topic_type,
            user_topic_type=user_topic_type,
        ),
    )
    # Add subscriptions for the sales agent: it will receive messages published to its own topic only.
    await runtime.add_subscription(TypeSubscription(topic_type=sales_agent_topic_type, agent_type=sales_agent_type.type))
    
    # Register the issues and repairs agent.
    issues_and_repairs_agent_type = await AIAgent.register(
        runtime,
        type=issues_and_repairs_agent_topic_type,  # Using the topic type as the agent type.
        factory=lambda: AIAgent(
            description="An issues and repairs agent.",
            system_message=SystemMessage(
                content="You are a customer support agent for ACME Inc."
                "Always answer in a sentence or less."
                "Follow the following routine with the user:"
                "1. First, ask probing questions and understand the user's problem deeper.\n"
                " - unless the user has already provided a reason.\n"
                "2. Propose a fix (make one up).\n"
                "3. ONLY if not satisfied, offer a refund.\n"
                "4. If accepted, search for the ID and then execute refund."
            ),
            model_client=model_client,
            tools=[
                execute_refund_tool,
                look_up_item_tool,
            ],
            delegate_tools=[transfer_back_to_triage_tool],
            agent_topic_type=issues_and_repairs_agent_topic_type,
            user_topic_type=user_topic_type,
        ),
    )
    # Add subscriptions for the issues and repairs agent: it will receive messages published to its own topic only.
    await runtime.add_subscription(
        TypeSubscription(topic_type=issues_and_repairs_agent_topic_type, agent_type=issues_and_repairs_agent_type.type)
    )
    
    # Register the human agent.
    human_agent_type = await HumanAgent.register(
        runtime,
        type=human_agent_topic_type,  # Using the topic type as the agent type.
        factory=lambda: HumanAgent(
            description="A human agent.",
            agent_topic_type=human_agent_topic_type,
            user_topic_type=user_topic_type,
        ),
    )
    # Add subscriptions for the human agent: it will receive messages published to its own topic only.
    await runtime.add_subscription(TypeSubscription(topic_type=human_agent_topic_type, agent_type=human_agent_type.type))
    
    # Register the user agent.
    user_agent_type = await UserAgent.register(
        runtime,
        type=user_topic_type,
        factory=lambda: UserAgent(
            description="A user agent.",
            user_topic_type=user_topic_type,
            agent_topic_type=triage_agent_topic_type,  # Start with the triage agent.
        ),
    )
    # Add subscriptions for the user agent: it will receive messages published to its own topic only.
    await runtime.add_subscription(TypeSubscription(topic_type=user_topic_type, agent_type=user_agent_type.type))
    

## Running the team

Finally, we can start the runtime and simulate a user session by publishing a `UserLogin` message to the runtime. The message is published to the topic ID with type set to `user_topic_type` and source set to a unique `session_id`. This `session_id` will be used to create all topic IDs in this user session and will also be used to create the agent ID for all the agents in this user session. To read more about how topic ID and agent ID are created, read [Agent Identity and Lifecycle](../core-concepts/agent-identity-and-lifecycle.html). and [Topics and Subscriptions](../core-concepts/topic-and-subscription.html).
    
    
    # Start the runtime.
    runtime.start()
    
    # Create a new session for the user.
    session_id = str(uuid.uuid4())
    await runtime.publish_message(UserLogin(), topic_id=TopicId(user_topic_type, source=session_id))
    
    # Run until completion.
    await runtime.stop_when_idle()
    await model_client.close()
    
    
    
    --------------------------------------------------------------------------------
    User login, session ID: 7a568cf5-13e7-4e81-8616-8265a01b3f2b.
    --------------------------------------------------------------------------------
    User:
    I want a refund
    --------------------------------------------------------------------------------
    TriageAgent:
    I can help with that! Could I ask what item you're seeking a refund for?
    --------------------------------------------------------------------------------
    User:
    A pair of shoes I bought
    --------------------------------------------------------------------------------
    TriageAgent:
    [FunctionCall(id='call_qPx1DXDL2NLcHs8QNo47egsJ', arguments='{}', name='transfer_to_issues_and_repairs')]
    --------------------------------------------------------------------------------
    TriageAgent:
    Delegating to IssuesAndRepairsAgent
    --------------------------------------------------------------------------------
    IssuesAndRepairsAgent:
    I see you're looking for a refund on a pair of shoes. Can you tell me what the issue is with the shoes?
    --------------------------------------------------------------------------------
    User:
    The shoes are too small
    --------------------------------------------------------------------------------
    IssuesAndRepairsAgent:
    I recommend trying a size up as a fix; would that work for you?
    --------------------------------------------------------------------------------
    User:
    no I want a refund
    --------------------------------------------------------------------------------
    IssuesAndRepairsAgent:
    [FunctionCall(id='call_Ytp8VUQRyKFNEU36mLE6Dkrp', arguments='{"search_query":"shoes"}', name='look_up_item')]
    --------------------------------------------------------------------------------
    IssuesAndRepairsAgent:
    [FunctionExecutionResult(content='item_132612938', call_id='call_Ytp8VUQRyKFNEU36mLE6Dkrp')]
    --------------------------------------------------------------------------------
    IssuesAndRepairsAgent:
    [FunctionCall(id='call_bPm6EKKBy5GJ65s9OKt9b1uE', arguments='{"item_id":"item_132612938","reason":"not provided"}', name='execute_refund')]
    --------------------------------------------------------------------------------
    IssuesAndRepairsAgent:
    [FunctionExecutionResult(content='success', call_id='call_bPm6EKKBy5GJ65s9OKt9b1uE')]
    --------------------------------------------------------------------------------
    IssuesAndRepairsAgent:
    Your refund has been successfully processed! If you have any other questions, feel free to ask.
    --------------------------------------------------------------------------------
    User:
    I want to talk to your manager
    --------------------------------------------------------------------------------
    IssuesAndRepairsAgent:
    I can help with that, let me transfer you to a supervisor.
    --------------------------------------------------------------------------------
    User:
    Okay
    --------------------------------------------------------------------------------
    IssuesAndRepairsAgent:
    [FunctionCall(id='call_PpmLZvwNoiDPUH8Tva3eAwHX', arguments='{}', name='transfer_back_to_triage')]
    --------------------------------------------------------------------------------
    IssuesAndRepairsAgent:
    Delegating to TriageAgent
    --------------------------------------------------------------------------------
    TriageAgent:
    [FunctionCall(id='call_jSL6IBm5537Dr74UbJSxaj6I', arguments='{}', name='escalate_to_human')]
    --------------------------------------------------------------------------------
    TriageAgent:
    Delegating to HumanAgent
    --------------------------------------------------------------------------------
    HumanAgent:
    Hello this is manager
    --------------------------------------------------------------------------------
    User:
    Hi! Thanks for your service. I give you 5 stars!
    --------------------------------------------------------------------------------
    HumanAgent:
    Thanks.
    --------------------------------------------------------------------------------
    User:
    exit
    --------------------------------------------------------------------------------
    User session ended, session ID: 7a568cf5-13e7-4e81-8616-8265a01b3f2b.
    

## Next steps

This notebook demonstrates how to implement the handoff pattern using AutoGen Core. You can continue to improve this design by adding more agents and tools, or create a better user interface for the User Agent and Human Agent.

You are welcome to share your work on our [community forum](https://github.com/microsoft/autogen/discussions).

## 5. Mixture of Agents

[fetch] tier=local status=ok extractor=readability
# Mixture of Agents

> Source: https://microsoft.github.io/autogen/stable/user-guide/core-user-guide/design-patterns/mixture-of-agents.html

--------------------------------------------------------------------------------
    Orchestrator-orchestrator:default:
    Received task: I have 432 cookies, and divide them 3:4:2 between Alice, Bob, and Charlie. How many cookies does each person get?
    --------------------------------------------------------------------------------
    Orchestrator-orchestrator:default:
    Dispatch to workers at layer 0
    --------------------------------------------------------------------------------
    Worker-worker:default/layer_0/worker_1:
    To divide 432 cookies in the ratio of 3:4:2 between Alice, Bob, and Charlie, you first need to determine the total number of parts in the ratio.
    
    Add the parts together:
    \[ 3 + 4 + 2 = 9 \]
    
    Now, you can find the value of one part by dividing the total number of cookies by the total number of parts:
    \[ \text{Value of one part} = \frac{432}{9} = 48 \]
    
    Now, multiply the value of one part by the number of parts for each person:
    
    - For Alice (3 parts):
    \[ 3 \times 48 = 144 \]
    
    - For Bob (4 parts):
    \[ 4 \times 48 = 192 \]
    
    - For Charlie (2 parts):
    \[ 2 \times 48 = 96 \]
    
    Thus, the number of cookies each person gets is:
    - Alice: 144 cookies
    - Bob: 192 cookies
    - Charlie: 96 cookies
    --------------------------------------------------------------------------------
    Worker-worker:default/layer_0/worker_0:
    To divide 432 cookies in the ratio of 3:4:2 between Alice, Bob, and Charlie, we will first determine the total number of parts in the ratio:
    
    \[
    3 + 4 + 2 = 9 \text{ parts}
    \]
    
    Next, we calculate the value of one part by dividing the total number of cookies by the total number of parts:
    
    \[
    \text{Value of one part} = \frac{432}{9} = 48
    \]
    
    Now, we can find out how many cookies each person receives by multiplying the value of one part by the number of parts each person receives:
    
    - For Alice (3 parts):
    \[
    3 \times 48 = 144 \text{ cookies}
    \]
    
    - For Bob (4 parts):
    \[
    4 \times 48 = 192 \text{ cookies}
    \]
    
    - For Charlie (2 parts):
    \[
    2 \times 48 = 96 \text{ cookies}
    \]
    
    Thus, the number of cookies each person gets is:
    - **Alice**: 144 cookies
    - **Bob**: 192 cookies
    - **Charlie**: 96 cookies
    --------------------------------------------------------------------------------
    Worker-worker:default/layer_0/worker_2:
    To divide the cookies in the ratio of 3:4:2, we first need to find the total parts in the ratio. 
    
    The total parts are:
    - Alice: 3 parts
    - Bob: 4 parts
    - Charlie: 2 parts
    
    Adding these parts together gives:
    \[ 3 + 4 + 2 = 9 \text{ parts} \]
    
    Next, we can determine how many cookies each part represents by dividing the total number of cookies by the total parts:
    \[ \text{Cookies per part} = \frac{432 \text{ cookies}}{9 \text{ parts}} = 48 \text{ cookies/part} \]
    
    Now we can calculate the number of cookies for each person:
    - Alice's share: 
    \[ 3 \text{ parts} \times 48 \text{ cookies/part} = 144 \text{ cookies} \]
    - Bob's share: 
    \[ 4 \text{ parts} \times 48 \text{ cookies/part} = 192 \text{ cookies} \]
    - Charlie's share: 
    \[ 2 \text{ parts} \times 48 \text{ cookies/part} = 96 \text{ cookies} \]
    
    So, the final distribution of cookies is:
    - Alice: 144 cookies
    - Bob: 192 cookies
    - Charlie: 96 cookies
    --------------------------------------------------------------------------------
    Orchestrator-orchestrator:default:
    Received results from workers at layer 0
    --------------------------------------------------------------------------------
    Orchestrator-orchestrator:default:
    Dispatch to workers at layer 1
    --------------------------------------------------------------------------------
    Worker-worker:default/layer_1/worker_2:
    To divide 432 cookies in the ratio of 3:4:2 among Alice, Bob, and Charlie, follow these steps:
    
    1. **Determine the total number of parts in the ratio**:
       \[
       3 + 4 + 2 = 9 \text{ parts}
       \]
    
    2. **Calculate the value of one part** by dividing the total number of cookies by the total number of parts:
       \[
       \text{Value of one part} = \frac{432}{9} = 48
       \]
    
    3. **Calculate the number of cookies each person receives** by multiplying the value of one part by the number of parts each individual gets:
       - **For Alice (3 parts)**:
         \[
         3 \times 48 = 144 \text{ cookies}
         \]
       - **For Bob (4 parts)**:
         \[
         4 \times 48 = 192 \text{ cookies}
         \]
       - **For Charlie (2 parts)**:
         \[
         2 \times 48 = 96 \text{ cookies}
         \]
    
    Thus, the final distribution of cookies is:
    - **Alice**: 144 cookies
    - **Bob**: 192 cookies
    - **Charlie**: 96 cookies
    --------------------------------------------------------------------------------
    Worker-worker:default/layer_1/worker_0:
    To divide 432 cookies among Alice, Bob, and Charlie in the ratio of 3:4:2, we can follow these steps:
    
    1. **Calculate the Total Parts**: 
       Add the parts of the ratio together:
       \[
       3 + 4 + 2 = 9 \text{ parts}
       \]
    
    2. **Determine the Value of One Part**: 
       Divide the total number of cookies by the total number of parts:
       \[
       \text{Value of one part} = \frac{432 \text{ cookies}}{9 \text{ parts}} = 48 \text{ cookies/part}
       \]
    
    3. **Calculate Each Person's Share**:
       - **Alice's Share** (3 parts):
         \[
         3 \times 48 = 144 \text{ cookies}
         \]
       - **Bob's Share** (4 parts):
         \[
         4 \times 48 = 192 \text{ cookies}
         \]
       - **Charlie's Share** (2 parts):
         \[
         2 \times 48 = 96 \text{ cookies}
         \]
    
    4. **Final Distribution**:
       - Alice: 144 cookies
       - Bob: 192 cookies
       - Charlie: 96 cookies
    
    Thus, the distribution of cookies is:
    - **Alice**: 144 cookies
    - **Bob**: 192 cookies
    - **Charlie**: 96 cookies
    --------------------------------------------------------------------------------
    Worker-worker:default/layer_1/worker_1:
    To divide 432 cookies among Alice, Bob, and Charlie in the ratio of 3:4:2, we first need to determine the total number of parts in this ratio.
    
    1. **Calculate Total Parts:**
       \[
       3 \text{ (Alice)} + 4 \text{ (Bob)} + 2 \text{ (Charlie)} = 9 \text{ parts}
       \]
    
    2. **Determine the Value of One Part:**
       Next, we'll find out how many cookies correspond to one part by dividing the total number of cookies by the total number of parts:
       \[
       \text{Value of one part} = \frac{432 \text{ cookies}}{9 \text{ parts}} = 48 \text{ cookies/part}
       \]
    
    3. **Calculate the Share for Each Person:**
       - **Alice's Share (3 parts):**
         \[
         3 \times 48 = 144 \text{ cookies}
         \]
       - **Bob's Share (4 parts):**
         \[
         4 \times 48 = 192 \text{ cookies}
         \]
       - **Charlie’s Share (2 parts):**
         \[
         2 \times 48 = 96 \text{ cookies}
         \]
    
    4. **Summary of the Distribution:**
       - **Alice:** 144 cookies
       - **Bob:** 192 cookies
       - **Charlie:** 96 cookies
    
    In conclusion, Alice receives 144 cookies, Bob receives 192 cookies, and Charlie receives 96 cookies.
    --------------------------------------------------------------------------------
    Orchestrator-orchestrator:default:
    Received results from workers at layer 1
    --------------------------------------------------------------------------------
    Orchestrator-orchestrator:default:
    Performing final aggregation
    --------------------------------------------------------------------------------
    Final result:
    To divide 432 cookies among Alice, Bob, and Charlie in the ratio of 3:4:2, follow these steps:
    
    1. **Calculate the Total Parts in the Ratio:**
       Add the parts of the ratio together:
       \[
       3 + 4 + 2 = 9
       \]
    
    2. **Determine the Value of One Part:**
       Divide the total number of cookies by the total number of parts:
       \[
       \text{Value of one part} = \frac{432}{9} = 48 \text{ cookies/part}
       \]
    
    3. **Calculate Each Person's Share:**
       - **Alice's Share (3 parts):**
         \[
         3 \times 48 = 144 \text{ cookies}
         \]
       - **Bob's Share (4 parts):**
         \[
         4 \times 48 = 192 \text{ cookies}
         \]
       - **Charlie's Share (2 parts):**
         \[
         2 \times 48 = 96 \text{ cookies}
         \]
    
    Therefore, the distribution of cookies is as follows:
    - **Alice:** 144 cookies
    - **Bob:** 192 cookies
    - **Charlie:** 96 cookies
    
    In summary, Alice gets 144 cookies, Bob gets 192 cookies, and Charlie gets 96 cookies.
